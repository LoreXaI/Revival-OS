# RAID1-BBL-02 · Replica isolata

La [guida](../../wiki/docs/testing/raid1-bbl-02.md) delimita le condizioni di impiego. Nessuna prova del repository richiede il NAS. Non eseguire sul PC i frammenti shell destinati ai guest. Escludere dispositivi a blocchi, condivisioni e ingressi non verificati. Non usare il ramo come sorgente di aggiornamenti ordinari.

## Estratto e riscontri

Dalla radice del checkout con Python 3.11 o successivo, seguire i controlli [del lettore](meta/README.md), [dei guasti su MD](md/README.md) e [della dashboard](ui/README.md). Il controllo dei limiti usa gli stessi argomenti del lettore su file regolari, per esempio `python3 -B tools/raid1-bbl-02/meta/boundary.py "$TMPDIR/fixture"`. I sei prefissi parziali sono dati sintetici con checksum rimasto vecchio. Non rappresentano la distribuzione degli errori del disco.

```sh
E=wiki/docs/testing/evidence/raid1-bbl-02/v1
(cd "$E" && sha256sum -c SHA256SUMS.txt)
python3 -B tools/raid1-bbl-02/review.py "$E"
```

Per controllare un'esportazione usare localmente `python3 -B tools/raid1-bbl-02/archive.py FILE.json` su un file privato. Verifica blocchi e archivio in memoria, senza estrazione o scrittura. Conservare il file su un supporto sicuro, poiché include informazioni sui dischi e copia dei metadati. Il riscontro locale di coerenza presuppone che la fonte sia affidabile. Non autorizza un ripristino.

## Composizione privata

Si riusano [ambiente e kit BBL-01](../raid1-bbl-01/README.md). REF è un checkout pulito di f0ca9462, NEW è questo ramo. B è la cartella della coppia p1.json e candidate.ext4 LCD, entrambi verificati prima dell'uso. LAB, V, L, XCC, CC, UT e JA hanno il significato della ricetta BBL-01. P è una directory nuova privata. Eseguire come utente di laboratorio senza privilegi sul PC, senza accessi al banco. La compilazione di riferimento deve corrispondere al contenuto effettivo della p1, compresi i quattro asset generati.

```sh
set -eu
umask 077
K=tools/raid1-bbl-02
O=tools/raid1-bbl-01
sh "$O/stage.sh" "$REF" "$P/ref"
for v in final replica; do
    sh "$O/stage.sh" "$NEW" "$P/stage-$v"
    python3 -B "$K/layer.py" "$B" "$L/eth-06/a/napi96" "$P/ref" "$P/stage-$v" "$P/$v"
done
diff -qr "$P/final" "$P/replica"
python3 -B "$O/g13.py" "$LAB" "$V" "$P/final/candidate.ext4" "$P/g13" >"$P/g13.json"
python3 -B "$K/matrix.py" "$LAB" "$V" "$P/final/candidate.ext4" "$P/matrix"
```

## Ciclo amministrativo

Preparare prima la coppia synthetic exact con la ricetta MD. Usare il percorso assoluto in MD. I nomi j9 sono solo etichette della replica. Controllare spazio reale e autorizzazione del turno prima di ogni avvio. Il processo riproduce i casi su copie private nuove. La root guest è la p1 LCD, con helper e gestore della nuova composizione forniti nel kit verificato. Il solo eseguibile layout sostituisce le condizioni fisiche di ammissione al controller con le condizioni del guest. Nessuna compilazione con STORAGE_QEMU_FIXTURE o BBL_META_FIXTURE entra nella p1.

```sh
sh "$K/fixture.sh" "$P/extra"
for c in clean kill busy silent idle resume rw sysro sb0 sb1; do
    python3 -B "$K/job.py" "$LAB" "$V" "$B/candidate.ext4" "$P/j9-$c" "$MD/exact" "$P/extra" "$c"
done
python3 -B "$K/replay.py" "$P/j9" >"$P/jobs.json"
python3 -B "$K/cold.py" "$LAB" "$V" "$B/candidate.ext4" "$P/cold" "$MD/exact" "$P/extra"
python3 -B "$K/services.py" "$LAB" "$V" "$B/candidate.ext4" "$P/services" "$MD/exact" "$P/extra"
```

Le console contengono le copie private dei metadati delle fixture. Non pubblicarle. Verificare che ogni start.json abbia gli ingressi attesi e che end.json leghi console e avvio. In cold il secondo avvio usa una copia della p2 sintetica rimasta dopo la terminazione del worker. La sessione termina con sync, non simula la perdita di alimentazione. Le durate del replay usano uptime del guest, da stop MD già concluso al ritorno del proprietario RO. Escludono lo spegnimento e la ripresa dei servizi, la preparazione e parte del controllo di esito.

La prova aggiuntiva con due lettori rallentati usa la stessa ricetta di services.py con una nuova directory di uscita e l'argomento finale `active`. Due FIFO regolano il consumo. Si registrano separatamente byte confrontati e codice di uscita del client. Con rete disattivata si usano il loopback del guest, Samba cifrato, NFSv3 e i launcher di prova. Per misurare la finestra nella prova ordinaria si rileva uptime prima di fermare ciascun server e al termine del suo avvio. Il client NFS con timeout breve è riservato alle sole letture della fixture.

Per rigenerare l'estratto con i log di tutte le suite private nelle rispettive directory, usare `python3 -B "$K/extract.py" "$P" "$P/public" services active`. I due ultimi argomenti indicano le directory relative a P per i due guest di servizio. Il manifesto viene compilato a parte dopo il controllo delle fonti. Le impronte di una nuova esecuzione cambiano anche per UUID e tempi. La verifica pubblica usa il manifesto depositato con l'estratto.

## Replica della revisione per il banco

Per riprodurre la p1 di qualifica usare i sorgenti di produzione a `8a5b391b` e gli strumenti di questo checkout. Il controllo aggiunto a `layer.py` verifica anche che la lettura locale della politica di protezione da ext4 produca un file non vuoto con l’impronta prevista. La nuova verifica conserva la p1 e il manifesto byte per byte.

```sh
K=tools/raid1-bbl-02
E=wiki/docs/testing/evidence/raid1-bbl-02
(cd "$E/v2" && sha256sum -c SHA256SUMS.txt)
(cd "$E/phy-v1" && sha256sum -c SHA256SUMS.txt)
python3 -B "$K/review_phy.py" "$E/v2"
python3 -B "$K/test_archive.py"
python3 -B "$K/test_member_pair.py"
python3 -B "$K/test_image_ext4.py"
```

Per ripetere il confronto sui grezzi privati servono le tre cartelle delle acquisizioni originali. GAP contiene `rd0.bin` e `rd1.bin` da 128 KiB. PRE contiene `super-rd0.bin` e `super-rd1.bin` da 4096 byte. POST contiene `rd0.bin` e `rd1.bin` da 8192 byte ciascuno, prima il registro e poi il superblocco. Gli ultimi due argomenti sono le dimensioni delle partizioni in settori da 512 byte. Il comando usa solo file regolari già acquisiti. Prima del confronto verificare le impronte delle acquisizioni nel deposito e l’associazione di ciascun ruolo.

```sh
python3 -B "$K/member_pair.py" "$GAP" "$PRE" "$POST" 3903891386 3903891386
```

Il confronto presuppone osservazioni di un RAID pulito. La prova del delta a freddo durante la conversione rimane responsabilità del gestore. Il confronto tra avvii o dopo il rimontaggio ammette il normale avanzamento dei contatori.
