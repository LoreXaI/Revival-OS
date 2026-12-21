# MEM-03 · Samba S1, invio diretto dei lotti contigui

[Proposta sperimentale](s1-direct.patch) per `candidate/1.91` a
`8caabe228351774008f58f93c66f67821f08e9f4`. SHA-256 della patch
`73dd5a9cf31c0d6c424c78b7290d97841a9c60fd37d0c0507e9eaadf042e0259`.
Prova funzionale su host Linux, con fixture pubbliche. Nessuna installazione sulla r5.

## Quali copie si evitano?

Nel primo passaggio di `buildroot/full-system/samba-s1/tx.c`, solo per READ già ammessa da
`tx_read`, un lotto interamente contenuto nel terzo vettore e senza prefisso o padding
può alimentare direttamente `sendmsg`. Il primo lotto e ogni coda da completare restano
raccolti in memoria privata. Anche `recv` scrive sempre lì. Il secondo passaggio,
il formato, la selezione del provider, le guardie di `bridge.c`, l'ABI e la politica di pubblicazione restano invariati.

| Dati del READ | Raccolta r5, B | Raccolta proposta, B | Lotti diretti pieni da 122.880 B | Altri B diretti |
|---|---:|---:|---:|---:|
| 8 MiB | 8.388.688 | 122.816 | 67 | 32.912 |
| 1 MiB | 1.048.656 | 122.816 | 7 | 65.680 |
| 6 × 8 MiB + 1 MiB | 51.380.784 | 859.712 | 409 | 263.152 |

La somma sintetica evita **50.521.072 B di copie utente**. Restano 423 operazioni CBC
e 423 ECB, il passaggio in-place, le copie interne ad AF_ALG e l'allocazione con
azzeramento di 122.912 B per risposta. Si aggiungono verifica dei limiti e avanzamento
del cursore. I [risultati sul NAS di NET e NET24](../net/README.md) riguardano il
prototipo autonomo. Restano da qualificare la build ARM con il vero worker S1, la
durata a carico ripetuto e il ritorno S0. Nessuna previsione di throughput o RAM.

Il chiamante deve rispettare `tx.h` e conservare l'esclusiva sui vettori sino al
ritorno sincrono anche in caso di annullamento. `valid` ne controlla la disgiunzione.
Il puntatore prestato non viene conservato oltre la chiamata. Il primo `accept4`
fallito prima di ogni invio lascia gli ingressi intatti. Un errore dopo un tentativo
di invio provoca scarto e azzeramento, senza nuovo tentativo sullo stesso messaggio.

## Riproduzione

Dalla directory della proposta, usare Git con l'oggetto r5 locale, Bash, GNU patch,
GCC, binutils, Python 3, ASan/UBSan, Nettle 3.10 e AF_ALG AES-NI dell'host.
`HEADERS` indica la directory assoluta verificata da `tools/smb-s1/headers.sha256`.
`NEW` è una nuova directory assoluta privata. Facoltativamente esportare
`HISTORICAL` con il percorso assoluto delle ricevute r5 originali.

```bash
HEADERS="$HEADERS" bash run.sh "$NEW"
```

[run.sh](run.sh) esporta due copie con `git archive`, applica la patch solo alla
seconda ed esegue per variante 30 taglie per provider, Nettle e AF_ALG locale.
Il confronto include contenuto e tag contro Nettle, 19 rifiuti, sei interruzioni,
concorrenza e i due guasti di accept. [probe.c](probe.c) osserva anche indirizzi
e lunghezze delle chiamate reali su sette taglie e due fasi del payload modulo 64
(1 e 56, quest'ultima porta i lotti diretti a fase 40), verifica gli ingressi prima
degli invii CBC e forza invio corto, ricezione corta e annullamento sul secondo
lotto. [compare.py](compare.py) confronta contatori e geometrie.
La prova host è passata, inclusi i sei casi aggiuntivi di scarto per variante.
Il ramo storico di `check.py` accetta le ricevute originali, mentre l'opzione
`--direct` le respinge. Il replay ARM926 con la root di riferimento S0 r5 è passato.
La verifica ARM usa Nettle, 30 confronti, 19 rifiuti, sei interruzioni, caricamento
del pacchetto S1 e ABI. Il provider Marvell del worker resta da provare sul banco.

Per ripeterlo in un altro albero r5 pulito con patch applicata, esportare
`CC`, `QEMU`, `HEADERS` e `PATCHELF` della toolchain r5 e usare
`bash tools/smb-s1/replay.sh "$S0_EXT4" "$NEW_ARM"`. Servono una destinazione nuova
e la root S0 con SHA-256 `f35602483a5360ba38b09661183f7a4dd1b6b21a3b4133827628c6d3233998c2`.

La procedura termina con `patch -R` e confronto integrale dei sorgenti ripristinati.
Per il controllo di applicabilità su una copia pulita della candidata usare dalla
radice `git apply --check "$PATCH"`, con `PATCH` percorso assoluto della proposta.
Dopo un'applicazione sperimentale fuori dalla candidata verificare
`git apply --reverse --check "$PATCH"` prima di `git apply --reverse "$PATCH"`.
