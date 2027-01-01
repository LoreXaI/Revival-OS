// smartctl only. The caller has already acquired IDENTIFY. Never open a disk.
#include <nettle/sha2.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <dirent.h>
#include <unistd.h>

bool revival_auto = false;
namespace {
using std::string;
const char cache[] = "/run/revival-drivedb";
string digest(const string &s)
{
  sha256_ctx h;
  uint8_t bytes[32];
  sha256_init(&h);
  sha256_update(&h,s.size(),reinterpret_cast<const uint8_t *>(s.data()));
  sha256_digest(&h,sizeof(bytes),bytes);
  string hex;
  for (auto v: bytes) {
    hex += "0123456789abcdef"[v>>4];
    hex += "0123456789abcdef"[v&15];
  }
  return hex;
}
bool hash_ok(const string &s)
{
  return s.size()==64 && s.find_first_not_of("0123456789abcdef")==string::npos;
}
bool ready()
{
  struct stat st;
  return !geteuid() && (!mkdir(cache,0700) || errno==EEXIST) &&
    !lstat(cache,&st) && S_ISDIR(st.st_mode) && !st.st_uid && (st.st_mode&07777)==0700;
}
string path(const string &name) { return string(cache)+"/"+name; }
string read_private(const string &name, size_t limit)
{
  int fd=open(path(name).c_str(),O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC|O_RDONLY);
  if (fd<0) return "";
  struct stat st;
  string s;
  if (!fstat(fd,&st) && S_ISREG(st.st_mode) && !st.st_uid && st.st_nlink==1 &&
      (st.st_mode&07777)==0600 && st.st_size>0 && st.st_size<=(off_t)limit) {
    s.resize(st.st_size);
    if (read(fd,&s[0],s.size())!=st.st_size) s.clear();
  }
  close(fd);
  return s;
}
bool publish(const string &name,const string &body)
{
  string tmp=path(".new.XXXXXX");
  int fd=mkstemp(&tmp[0]);
  if (fd<0) return false;
  bool ok=!fchmod(fd,0600) && write(fd,body.data(),body.size())==(ssize_t)body.size();
  if (close(fd) || !ok || rename(tmp.c_str(),path(name).c_str())) {
    unlink(tmp.c_str());
    return false;
  }
  return true;
}
bool parse(const string &s, drive_database &db)
{
  if (s.empty() || s.find('\0')!=string::npos) return false;
  FILE *fp=fmemopen(const_cast<char *>(s.data()),s.size(),"r");
  if (!fp) return false;
  bool ok=parse_drive_database(parse_ptr(fp),db,"Revival profile");
  fclose(fp);
  return ok;
}
bool compatible(drive_database &db)
{
  if (db.size()<3 || get_dbentry_type(&db[0])!=DBENTRY_VERSION) return false;
  unsigned defaults=0, versions=0;
  for (unsigned i=0;i<db.size();i++) {
    if (get_dbentry_type(&db[i])==DBENTRY_VERSION) versions++;
    if (get_dbentry_type(&db[i])==DBENTRY_ATA_DEFAULT) {
      defaults++;
      if (!*db[i].presets) return false;
    }
  }
  return defaults==1 && versions==1;
}
const char *defaults(drive_database &db)
{
  for (unsigned i=0;i<db.size();i++)
    if (get_dbentry_type(&db[i])==DBENTRY_ATA_DEFAULT) return db[i].presets;
  return nullptr;
}
// SMART attributes are interpreted after lookup_drive_apply_presets().
// Replace the whole set, never overlay changed defaults onto old ones.
bool apply_defaults(drive_database &db)
{
  const char *p=defaults(db);
  if (!p || !strcmp(p,builtin_knowndrives[1].presets)) return true;
  ata_vendor_attr_defs next;
  if (!parse_default_presets(p,next)) return false;
  default_attr_defs=next;
  return true;
}
static std::string exact_ere(const char *p)
{
  if (!*p) return "";
  std::string s("^");
  for (; *p; ++p) {
    if (*p=='.') s+="[.]";
    else if ((*p>='a' && *p<='z') || (*p>='A' && *p<='Z') ||
             (*p>='0' && *p<='9') || *p=='-' || *p==' ' || *p=='_') s+=*p;
    else return "";
  }
  return s+"$";
}
static std::string quote_db(const char *p)
{
  std::string s("\"");
  for (; *p; ++p) {
    switch (*p) {
    case '\n': s+="\\n"; break;
    case '\\': case '"': s+='\\'; s+=*p; break;
    default: if ((unsigned char)*p<32) return ""; s+=*p;
    }
  }
  return s+"\"";
}
string key(const string &model,const string &fw,const string &gen)
{
  return digest(PACKAGE_VERSION "\n" REVIVAL_PIN "\n"+gen+"\n"+model+"\n"+fw);
}
bool save_profile(const string &model,const string &fw,const string &gen,
                  drive_database &db,const drive_settings &d)
{
  string m=exact_ere(model.c_str()), f=exact_ere(fw.c_str());
  if (m.empty() || f.empty()) return false;
  string family=quote_db(d.modelfamily), warn=quote_db(d.warningmsg), pre=quote_db(d.presets);
  string ver=quote_db(db[0].modelfamily);
  if (family.empty() || warn.empty() || pre.empty() || ver.empty()) return false;
  string payload="{"+ver+",\"-\",\"-\",\"Version information\",\"\"},\n{"+
    family+","+quote_db(m.c_str())+","+quote_db(f.c_str())+","+warn+","+pre+"},\n";
  const char *def=defaults(db);
  if (!def) return false;
  if (strcmp(def,builtin_knowndrives[1].presets)) {
    string predef=quote_db(def);
    if (predef.empty()) return false;
    payload+="{\"DEFAULT\",\"-\",\"-\",\"Default settings\","+predef+"},\n";
  }
  string pin=key(model,fw,gen);
  string ids=model+"\n"+fw+"\n";
  // A real -B +FILE. Hash the bytes, never accept a version comment alone.
  return publish("id-"+digest(ids),ids) &&
    publish("profile-"+pin,"/*"+digest(pin+payload)+"*/\n"+payload);
}
} // namespace

int revival_validate(const char *hash, bool rebuild)
{
  if (!hash_ok(hash) || knowndrives.custom_size()!=knowndrives.size() ||
      !compatible(knowndrives)) return 1;
  if (!rebuild) return 0;
  if (!ready() || digest(read_private(string(hash)+".h",2*1024*1024))!=hash) return 1;
  DIR *dir=opendir(cache);
  if (!dir) return 1;
  int rc=0;
  while (dirent *entry=readdir(dir)) {
    string file=entry->d_name;
    if (file.compare(0,3,"id-") || !hash_ok(file.substr(3))) continue;
    string ids=read_private(file,50);
    size_t i=ids.find('\n');
    if (ids.empty() || ids.back()!='\n' || i>=ids.size()-1 || digest(ids)!=file.substr(3)) continue;
    string model=ids.substr(0,i), fw=ids.substr(i+1,ids.size()-i-2);
    auto d=lookup_drive(model.c_str(),fw.c_str());
    if (d && !save_profile(model,fw,hash,knowndrives,*d)) rc=1;
  }
  closedir(dir);
  return rc;
}

static const drive_settings * revival_lookup(const char *model,const char *firmware,
                                              std::string &version)
{
  // Preserve all overrides. An explicit -B (including local rules) bypasses
  // automatic precedence entirely. smartd has a different object lifetime.
  if (!revival_auto || knowndrives.custom_size() || !ready())
    return lookup_drive(model,firmware,&version);
  revival_auto=false;
  string gen=read_private("active",65);
  if (gen.size()==65 && gen.back()=='\n' && hash_ok(gen.substr(0,64))) gen.resize(64);
  else gen.clear();
  string pin=key(model,firmware,gen);
  string s=read_private("profile-"+pin,16384);
  // Same parser, first-match lookup and preset machinery as -B +FILE, after
  // IDENTIFY so a replacement cannot inherit the previous occupant's match.
  static drive_database priority, full;
  if (s.size()>69 && s.substr(0,69)=="/*"+digest(pin+s.substr(69))+"*/\n" &&
      parse(s,priority) && (priority.size()==2 || (priority.size()==3 && compatible(priority))) &&
      get_dbentry_type(&priority[0])==DBENTRY_VERSION && apply_defaults(priority))
    if (auto hit=lookup_drive(model,firmware,&version,priority)) return hit;
  drive_database *db=&knowndrives;
  if (!gen.empty()) {
    string table=read_private(gen+".h",2*1024*1024);
    if (digest(table)!=gen || !parse(table,full) || !compatible(full) || !apply_defaults(full))
      return lookup_drive(model,firmware,&version);
    db=&full;
  }
  auto hit=lookup_drive(model,firmware,&version,*db);
  if (hit) save_profile(model,firmware,gen,*db,*hit);
  return hit;
}
