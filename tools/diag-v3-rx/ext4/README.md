# Il prefisso confermato sopravvive all’arresto del guest?

**Sì, nelle due prove funzionali su ARM926 emulato.** Dopo il riavvio
il kernel ha recuperato dal journal tutti i 16.777.253 byte confermati
e nessuno dei 262.161 byte della coda senza fsync. La prova riguarda
il prototipo ext4 guarded di ASYM-01, separato dal profilo tmpfs di
DIAG-V3-RX. Non autorizza dati persistenti sul NAS.

| Ordine e profilo | WRITE e COMMIT al controllo | Pagine adottate | Inode prima del replay | Dimensione dopo replay |
|---|---|---|---|---|
| 1 · g1 · 25 | 65 e 1 | 3.966 su 4.096 idonee | 0 B | 16.777.253 B |
| 2 · c1 · 20 | 65 e 1 | 0, cessione spenta | 0 B | 16.777.253 B |

Il prefisso è composto da 16 MiB più 37 B. SHA-256
`73f1fffb063e4a2213832bc3540eeb2916560287c1e1a32839863a7474905d5c`.
Il programma ARM e il controllo Python generano indipendentemente
una parola distinta per posizione su tutto il trasferimento. La coda
segue il prefisso senza allineamento. È confermato solo il ritorno della
pwrite del client sulla coda. Non è misurata la sua eventuale consegna
al server. Nessuna garanzia di persistenza o perdita della coda è deducibile.

## Perimetro e ordine della prova

Il [riesame della proprietà](../ownership/ext4.md) distingue copia e
cessione. Si riusano il kernel Linux 6.12.119-opt01 guarded `e6726269`
e i sei moduli del kit ASYM-01 immutati, le guardie SHA e ABI del
modulo RAID1 LDMIA-U, il file di controllo da 8 MiB e il prefisso della
fixture di servizi guard1. Origini verificabili in
[ASYM-01](https://github.com/LoreXaI/Revival-OS/tree/258e5d8422b94901dc077da18a8e95a4d0bef497/tools/kirkwood-sim/asym01/convergence/nfs)
e [RAID1-OPT-02](https://github.com/LoreXaI/Revival-OS/tree/11f62d77d875f4bd9d5f309120771cd2bef9480f/tools/raid1-opt-02/guest).
Nessuna ricompilazione del kernel. Nessun accesso all’albero dei sorgenti
archiviato. La fixture usa 256 MiB, nessuna scheda di rete, loopback,
NFSv3 TCP N256 con due worker, export sync, secure, all_squash, radice
isolata, file precreato 0600. RAID1 metadata 1.0 su due dispositivi
sintetici, ext4 a blocchi da 4096 B, delalloc e data=ordered.

1. Per ogni profilo si avvia un guest nuovo. Si sincronizzano nome e
   file vuoto prima della dose. Dopo fsync e close riusciti sul client,
   si confrontano i byte e il limite EOF dal file locale ext4. Seguono contatori
   e controllo RAID. Gli RPC riportati precedono la coda. Nessuna
   ritrasmissione o timeout in questi conteggi. Solo nel 25 sono
   richieste adozioni positive. Il programma aggiunge la coda, emette
   il segnale di disponibilità e resta fermo col file aperto. Il
   supervisore termina il proprio QEMU con SIGKILL e verifica il segnale.
2. Un nuovo avvio usa copie indipendenti e verificate dei due membri.
   Il mount ro permette il replay del journal su md0 scrivibile. Il
   messaggio di recupero ext4, la lettura del contenuto e del controllo
   preesistente, lo smontaggio e i cinque passaggi di e2fsck -fn sono
   richiesti. Seguono arresto di md0, riassemblaggio in sola lettura
   e secondo confronto su ro,noload. La console di g1 mostra una
   risincronizzazione in corso. L’assenza di tale riga in c1 non esclude
   lavoro analogo.
3. Per distinguere l’effetto della risincronizzazione si controllano
   separatamente i due membri originali e i due dopo il riavvio.
   L’area dati di 130.944 settori da 512 B comincia al settore 2.048
   di ogni dispositivo. Gli offset MD sono zero. Le due aree dati di
   ogni coppia hanno impronte uguali già prima del riavvio. Tutti i
   membri interrotti riportano needs_recovery e Journal start 9.
   Su una copia di ciascuna area il solo replay con e2fsck -p -E
   journal_only recupera il prefisso e il file preesistente. Il successivo
   e2fsck -fn restituisce zero ma segnala valori globali obsoleti dei
   blocchi e degli inode liberi in entrambi i profili. Nessuna riparazione
   ulteriore è applicata. Sulle quattro aree dopo il recupero del kernel
   quei messaggi sono assenti anche al controllo offline.

L’arresto elimina lo stato RAM del guest. I file backing restano sullo
stesso host in tmpfs. Non c’è isolamento fisico fra client, server e
dischi. Restano aperti perdita di alimentazione, cache dei dischi,
scritture incomplete, arresto durante il commit, EIO del journal,
concorrenza con mmap e truncate. Una coppia funzionale non fornisce
una stima di affidabilità o prestazione.

## Verifica senza nuovi avvii

Dalla presente directory, con Python 3.11 o successivo e l’estratto
pubblico. Il controllo verifica coerenza e pin del codice. Il confronto
delle console o delle immagini richiede l’archivio privato.

```sh
python3 -B reduce.py --verify "$PUBLIC"
python3 -B test_evidence.py "$PUBLIC"
```

Per le prove private usare R come radice del registro locale. Il replay
integrale richiede pexpect, e2fsprogs 1.47.2 e zstd. Non montare le
immagini. Per riprodurre le impronte del replay host,
`verify_images.py` verifica gli archivi estratti in tmpfs, ripete
i confronti e normalizza solo nella copia in memoria i campi s_wtime e
checksum del superblocco usando i valori della prima esecuzione. Senza
questa normalizzazione l’ora host aggiornata dal replay cambia il digest
dell’immagine derivata. I file sorgente e i byte dei dati rimangono invariati.

```sh
set -eu
umask 077
export R G="$R/out/worktrees/raid1-opt-02/tools/raid1-opt-02/guest"
export TMPDIR="$(mktemp -d /dev/shm/rx-ext4.XXXXXXXX)"
D="$R/out/lab-results/diag-v3-rx/c/ext4"
nice -n 19 python3 -B reduce.py "$D" | cmp - "$PUBLIC"
nice -n 19 python3 -B verify_images.py
```

## Nuova esecuzione solo su deposito nuovo e in finestra autorizzata

Usare un registro separato con gli stessi ingressi verificati, variabili
come sopra e cartelle g1 e c1 assenti. Quattro boot, uno alla volta.
Il supervisore rifiuta destinazioni esistenti. Non eseguire le componenti
shell interne al guest sulla macchina ospite. Le impronte delle nuove
immagini e i contatori possono cambiare.

```sh
set -eu
set -o pipefail
mkdir -p "$D"
for item in g1:25 c1:20
do
    k=$(echo "$item" | cut -d: -f1)
    mode=$(echo "$item" | cut -d: -f2)
    nice -n 19 python3 -B run.py cut "$k" "$mode"
    nice -n 19 python3 -B run.py replay "$k"
    nice -n 19 tar --sparse -C "$TMPDIR" -cf - "$k/member0" "$k/member1" "$k/copy-replay0" "$k/copy-replay1" |
        nice -n 19 zstd --quiet --single-thread --long=27 -2 -o "$D/$k/images.tar.zst"
done
nice -n 19 python3 -B audit.py
nice -n 19 python3 -B reduce.py "$D"
```
