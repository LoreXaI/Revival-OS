# OPT-04 · identità WWID

Eseguire da radice del worktree, in una shell privata nice 19. Il deposito
`$R` è la radice principale del laboratorio. I percorsi nella seconda prova
sono locali e non richiedono un guest completo.

```sh
. "$R/out/r4-smb-copies/env.sh"
I="$R/out/lab-results/raid1-bbl-02/a/v2/candidate.ext4"
python3 -B tools/opt-04/identity/compare.py --headers "$HEADERS" --runs 24
python3 -B tools/opt-04/identity/compare.py --headers "$HEADERS" --arm "$CC" "$QEMU" "$I" --runs 8
```

[compare.py](compare.py) usa come riferimento health.c alla base
`0e5b5064`. Inserisce soltanto la funzione fingerprint del checkout
con `HEALTH_NETTLE`, per isolare il costo rispetto alle altre modifiche.
La terza prova host adatta la stessa codifica esadecimale a OpenSSL.
[probe.c](probe.c) esercita 16 coppie sintetiche, con uguaglianza,
assenza, spazi, maiuscole e lunghezze fino al limite di 128 byte.
I risultati devono coincidere con hashlib e con il percorso BusyBox,
compresi i prefissi delle chiavi e il ripiego su diskseq. L'altro percorso
esercita il comando bbl su una directory sintetica assente.

La metrica è CPU host utente e sistema in µs per nuova esecuzione,
inclusi i figli, con due ordini simmetrici. Non comprende il supervisore
né la raccolta completa. Nel confronto del 1 gennaio 2027, i due WWID
costano 1.553/1.535 µs con BusyBox, 1.989/2.030 µs con libcrypto e
543/503 µs con Nettle. Su bbl indisponibile il riferimento costa 476/473 µs
e Nettle 575/539 µs. Misurare separatamente il costo di caricamento anche
quando manca il digest. Il richiamo da bbl è frequente in più percorsi della
1.91.

In modalità ARM si estraggono solo il loader, le librerie necessarie e
BusyBox da una copia p1 BBL-02 `bfbc1f3f`. Per l'applet del riferimento
si lancia un secondo emulatore esplicitamente, conservando fork e pipe.
I tempi comprendono questo costo artificiale. L'esecuzione qemu-arm
controlla la compatibilità funzionale. Non permette previsioni temporali
sul Kirkwood.

Buildroot 2025.02.20 seleziona Nettle tramite Samba4 e GnuTLS. La p1 ha
già libnettle.so.8.10 `1daa3b8a`. Per l'opzione servono comunque gli header
di sviluppo e il link `-l:libnettle.so.8`. Senza la definizione
`HEALTH_NETTLE` resta disponibile il percorso storico.
