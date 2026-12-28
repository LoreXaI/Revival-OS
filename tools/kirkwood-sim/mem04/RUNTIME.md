# MEM-04 · Quali soglie TCP erano effettive?

Metodo 1.1, main 6e61704 verificato nella campagna, addendum su 6bd68ed. Solo archivio locale, nessuna lettura corrente dei dispositivi. Prima del censimento si distinguono tre riscontri ammissibili. Per lo spazio di rete occorre una lettura di `tcp_notsent_lowat` o `tcp_shrink_window` dello stesso endpoint e avvio. Per il singolo mittente serve una lettura o impostazione verificata di `TCP_NOTSENT_LOWAT` sul socket interessato. I byte ancora da inviare e il comportamento della finestra sono controlli separati. Previsioni del sorgente e misure dei guest restano distinte.

**Sul NAS e sui peer esterni entrambi i sysctl e l'opzione dei socket storici restano ignoti.** Fra 56.398 file testuali i due soli riscontri sono le copie identiche di `tcp_output.c` in ETH-06 F6 89, SHA-256 `cad293f6745f0f2f560690b1d4248df8962abe067917ee75411fd02c88f25989`. Alle righe 291 e 3134 la riduzione della finestra dipende dal sysctl del ricevente e dal fattore di scala non nullo. Non è una misura del parametro in uso.

673 file contengono `notsent_bytes`, fra cui 149 campioni per lato nei soli `endpoint-pair.json`. Sono occorrenze d'archivio, comprese copie. In B2/526 entrambi gli endpoint riportano zero al primo e all'ultimo campione. Il picco intermedio e la soglia restano ignoti.

Nelle prime due serie di controllo della soglia in QEMU MEM-04 il mittente verifica l'opzione con `getsockopt`. In [lowat](lowat.py) 12 socket riportano zero e 8 ciascuno 16, 64 o 256 KiB. In [nonblock](nonblock.py) 12 riportano zero e 8 riportano 64 KiB. Il valore zero del socket rinvia al sysctl del suo spazio di rete, non acquisito in quelle due serie. BOUNDARY misura direttamente 4.294.967.295 sui nuovi guest, il kernel diagnostico conferma anche tcp_shrink_window a zero. Questi esiti non attestano le macchine fisiche. L'eventuale ripresa richiede i due sysctl contemporanei nello spazio di rete corretto e l'opzione sul socket effettivo, conservando direzione, avvio e scala negoziata.

## Replica locale

Dalla radice privata `lab-results` su questo albero. Censimento nominale dei formati elencati, senza ricorrere a immagini disco, archivi compressi, file binari con NUL, collegamenti o file oltre 32 MiB. Restano fuori dati privi del nome della chiave, opzioni solo numeriche o non registrate. Nessuna deduzione dalle impostazioni odierne.

```python
from collections import Counter
import json, os, re, stat
from pathlib import Path

roots = """eth-06/a eth-06/b sys-01/b mem-02/b mem-03 mem03-close/b
rc191-r5 rc191-smb-s1 qk-net-01 qk-ram-01/b sim-07 sim-07b sim-07c""".split()
suffix = ".json .jsonl .raw .txt .log .stdout .stderr .csv .tsv .conf .out .trace .yaml .toml .py .c .sh .md".split()
target = re.compile(rb"notsent[-_ ]?lowat|shrink[-_ ]?window", re.I)
count = Counter()
for root in roots:
    assert not Path(root).is_symlink()
    for folder, dirs, names in os.walk(root, followlinks=False):
        for name in names:
            p = Path(folder) / name
            s = p.lstat()
            if not stat.S_ISREG(s.st_mode) or p.suffix.lower() not in suffix or s.st_size > 32*2**20:
                continue
            b = p.read_bytes()
            if b"\0" in b:
                continue
            count["text"] += 1
            if target.search(b):
                print("review", p)
                count["hits"] += 1
            if b"notsent_bytes" in b:
                count["queue"] += 1
            if name == "endpoint-pair.json":
                for row in json.loads(b).get("rows", []):
                    for key in ("nas", "pc"):
                        if "notsent_bytes" in ((row.get(key) or {}).get("tcp") or {}):
                            count[key] += 1
print(count)
for mode in ("lowat", "nonblock"):
    base = Path("mem-04") / mode
    assert "getsockopt(fd,IPPROTO_TCP,TCP_NOTSENT_LOWAT" in (base/"eth06/qk_tcp/endpoint.c").read_text()
    rows = map(json.loads, (base/"guest.jsonl").read_text().splitlines())
    print(mode, Counter(x["results"][x["case"]["source"]]["lowat"] for x in rows))
```
