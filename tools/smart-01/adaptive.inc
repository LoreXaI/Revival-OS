// Lab only, included after lookup_drive() in a separate smartctl 7.4.
// Never installed. FD 3 is a trusted synthetic guest record, not a user file.
// Emit only exact identities representable without ambiguous ERE escapes.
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
static std::string record(unsigned i, const char *model, const char *firmware,
                          const char *pin=DB_PIN)
{
  if (i>=knowndrives.size() || get_dbentry_type(&knowndrives[i])!=DBENTRY_ATA ||
      get_dbentry_type(&knowndrives[0])!=DBENTRY_VERSION) return "";
  const drive_settings &d=knowndrives[i];
  std::string m=exact_ere(model), f=exact_ere(firmware);
  if (m.empty() || f.empty()) return "";
  std::string family=quote_db(d.modelfamily), warn=quote_db(d.warningmsg), pre=quote_db(d.presets);
  if (family.empty() || warn.empty() || pre.empty()) return "";
  char index[32];
  snprintf(index,sizeof index,"/*%08u ",i);
  return std::string(index)+PACKAGE_VERSION+" "+pin+" */\n{"+
    quote_db(knowndrives[0].modelfamily)+",\"-\",\"-\",\"Version information\",\"\"},\n{"+
    family+","+quote_db(m.c_str())+","+quote_db(f.c_str())+","+warn+","+pre+"},\n";
}
static const drive_settings *adaptive_lookup(const char *model, const char *firmware,
                                              std::string &version)
{
  const char *mode=getenv("LAB_PROFILE");
  const bool eligible = mode && !knowndrives.custom_size() &&
    knowndrives.size()==builtin_knowndrives_size;
  if (eligible && !strcmp(mode,"direct")) {
    char text[4096]={};
    ssize_t n=read(3,text,sizeof(text)-1);
    unsigned i;
    if (n>0 && sscanf(text,"/*%8u ",&i)==1 &&
        record(i,model,firmware)==std::string(text,n)) {
      parse_version(version,builtin_knowndrives[0].modelfamily);
      return &builtin_knowndrives[i];
    }
  }
  const drive_settings *d=lookup_drive(model,firmware,&version);
  if (eligible && d && !strcmp(mode,"learn")) {
    std::string s=record(d-builtin_knowndrives,model,firmware);
    if (!s.empty() && write(3,s.data(),s.size())!=(ssize_t)s.size()) _exit(116);
  }
  return d;
}

// Isolated -P showall MODEL FW extension. Rebuild only one known identity,
// offline, after the test harness pins a complete immutable update.
static int regenerate(const char *model,const char *firmware)
{
  const char *pin=getenv("LAB_TABLE");
  if (!pin || strlen(pin)!=64 || strspn(pin,"0123456789abcdef")!=64 ||
      !firmware || !knowndrives.size() || knowndrives.custom_size()!=knowndrives.size())
    return 111;
  unsigned defaults=0, versions=0;
  for (unsigned i=0;i<knowndrives.size();i++) {
    const drive_settings &d=knowndrives[i];
    if (get_dbentry_type(&d)==DBENTRY_VERSION) versions++;
    if (get_dbentry_type(&d)==DBENTRY_ATA_DEFAULT) {
      defaults++;
      if (strcmp(d.presets,builtin_knowndrives[1].presets)) return 112;
    }
  }
  if (defaults!=1 || versions!=1) return 113;
  const drive_settings *d=lookup_drive(model,firmware);
  if (!d) return 114;
  for (unsigned i=0;i<knowndrives.size();i++) if (d==&knowndrives[i]) {
    std::string s=record(i,model,firmware,pin);
    return (!s.empty() && write(3,s.data(),s.size())==(ssize_t)s.size())?0:115;
  }
  return 116;
}
