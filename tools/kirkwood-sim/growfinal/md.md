# GROW-FINAL-01 · Protezioni MD in ARM926

Il [runner](md.py) recupera la [fixture Virtio-SCSI di READ-04B](../read04/virt04b/README.md) per iniettare due errori reali dal punto di vista del guest. La [prova aggiuntiva](md.sh) è un frammento incluso esclusivamente dal runner nel guest. Non eseguirla sulla macchina host. Nessuna interfaccia di rete, p1 RC2 67d1d758 montata in sola lettura noload, cinque immagini sintetiche per kit e dati.

La configurazione dei guest PIPELINE non include il controller Virtio. Si usa quindi un solo albero di compilazione privato rilocato da READ-04B con configurazione 40c6b42a e i quattro sorgenti delle sonde della rispettiva variante GROW-FINAL-01 verificati per impronta. Il runner ripristina raid1.c originale e carica il solo modulo LDMIA-U 6ec4adcd. Il marcatore RR-RETURN ereditato indica il termine della fase di controllo delle copie. Nessun selettore alternativo è attivato. Si conserva il controllo negativo di impronta e ABI.

## Due verifiche indipendenti in ciascun avvio

1. Prima di creare ext4 si esegue O_DIRECT da 4096 byte al settore MD 32768, con EIO singolo su sdb al settore fisico sintetico 34816. La verifica richiede l'errore effettivo, la ripianificazione, il log della destinazione e il contenuto corretto. La dicitura del kernel «other mirror» può riferirsi allo stesso slot dopo la correzione. Si induce poi il degrado e si verifica il recupero con errore di scrittura persistente sul ricambio sdd. La BBL copre la sentinella anche con [UU]. Si esigono copia sdd errata, peer corretto e lettura MD corretta prima della sostituzione con sde. Seguono check a zero mismatch e impronte verificate dell'intera area dati di 130944 settori per membro. Queste prove dirette servono a isolare MD e non attraversano GROW.
2. Su ext4 si rilegge cinque volte a freddo lo stesso file di 40 MiB, costituito da cinque copie del payload noto, in blocchi da 128 KiB con MD128. Si controllano gli stati agli estremi delle letture. L'intero file deve corrispondere al digest atteso a ogni passaggio. Per i primi settori delle BIO e i marcatori si osservano le pagine da 3968 inclusa a 4864 esclusa. Le concessioni devono essere presenti in stato regolare, assenti sia durante check a due membri sia durante degrado e ricostruzione e di nuovo presenti a ricostruzione terminata. Il ricambio di quest'ultima ricostruzione è sdb, il cui unico guasto di lettura era già stato consumato. Si verificano anche BBL vuota sul ricambio, verifica e riparazione MD, riassemblaggio in sola lettura, digest del payload ed e2fsck.

Il riduttore elimina a turno 15 testimoni in ciascuna console e verifica il rifiuto. Sono controlli offline sui criteri del replay. La prova non introduce errori concorrenti durante le BIO anticipate e non misura latenze del silicio. Le BIO sono viste prima di MD e di eventuali fusioni. Nella finestra osservata contano le posizioni iniziali, anche quando una richiesta termina oltre il bordo.

## Riproduzione

Dalla radice tools/kirkwood-sim nel laboratorio, dopo la preparazione dei quattro alberi strumentati in `$IN`. Il percorso di compilazione comune impone esecuzione seriale. Per un replay delle console archiviate basta il comando report sul deposito già prodotto.

~~~sh
set -eu
R=$(realpath "$(git rev-parse --path-format=absolute --git-common-dir)/..")
L="$R/out/lab-results"
IN="$L/grow-final-01"
D=$(mktemp -d "$L/md-final.XXXXXXXX")
PY="$R/out/smb-191-server/env/bin/python"
for mode in E256 G512 E256-R G512-R; do
    nice -n 19 "$PY" -B -m growfinal.md boot "$R" "$IN" "$D" "$mode"
done
nice -n 19 python3 -B -m growfinal.md report "$D" > "$D/md.json"
~~~

Per una nuova esecuzione i tempi e gli identificativi di build possono cambiare. Confrontare gli esiti delle verifiche semantiche di ogni profilo con quelli archiviati. Le immagini restano nel deposito privato.
