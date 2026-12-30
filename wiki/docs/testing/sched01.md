# SCHED-01 · Quanto coordinamento serve a Revival OS?

**Aggiornamento sulla 1.91** · [SCHED-00, check LDMIA-U e domanda dopo la partenza](sched00.md). I risultati storici seguenti conservano i riferimenti originali.

**Quaderno di ricerca · 28 dicembre 2026 · TS-419P+, ARM926 single-core.** Prima di progettare un coordinatore, misurare la contesa che rimane dopo aver eliminato il lavoro evitabile e distribuito meglio i lotti nei singoli sottosistemi. Se i produttori locali proteggono già le consegne e fanno avanzare la manutenzione, è accettabile conservare il sistema attuale.

Ramo `experimental/sched-01` derivato da `candidate/1.91` a `c2d0cab`. Ricognizione di C secondo il [Metodo 1.1 di main](https://github.com/LoreXaI/Revival-OS/blob/6e61704/wiki/docs/testing/metodo-laboratorio.md). **Nessun mandato implementativo, nuova sonda, accesso al banco o scelta di architettura.** La [composizione 96](p4.md) resta distinta dalle modifiche successive della candidata e dalla stabile. Le pagine ereditate descrivono le rispettive versioni.

[Indice dei collaudi](index.md) · [Laboratorio ufficiale](https://github.com/LoreXaI/Revival-OS/blob/main/wiki/docs/testing/laboratorio.md) · [Prove e riproduzione](#prove)

## Quanta domanda può evitare il produttore? {#domanda}

**Addendum DOM · Ricerca su `8e69eaf`.** Nel guest MEM-04 sono bastate le stesse letture applicative da 128 KiB con un suggerimento per apertura per passare da 8.196 a 4.104 letture completate sul dispositivo, a pari settori e con zero fusioni conteggiate. Si osserva un risparmio di CPU di processo dell'8,32% nella scansione e del 5,35% sul lavoro completo. Rimangono da misurare gli effetti sui servizi concorrenti e sul NAS fisico.

| Domanda | Dove cercare la risposta |
|---|---|
| Dove si recupera lavoro? | [32 scansioni, costo dell'intera dose e revisione della priorità di DEP-03](sched01-domanda.md) |
| Perché il p95 cambia segno? | [Residenza, storia degli accessi e fasi prima del trattamento](sched01-cache.md). A 192 MiB le regressioni passano da 4/4 sull'intera sessione a 1/4 dalla scansione senza intervalli fra fasi |
| Quale limite può spezzare un lotto? | [Dalla richiesta alla page cache, BIO, RAID1, SCSI ed EDMA](sched01-geometria.md) |
| Quale decisione richiede una vista comune? | [Otto produttori, il caso aMule e quattro scelte architetturali](sched01-produttori.md) |
| Cosa è già stato tentato? | [Anticipo, aggregazione, ammissione e precedenti esterni](sched01-precedenti.md) |
| Quali misure cambierebbero la decisione? | [Costi, inventario e ipotesi DOM-01–11](sched01-mem04c.md). MEM-04C rimane da autorizzare separatamente |

**Estratti DOM v1** · [Scansioni e dosi](evidence/sched01/dom-v1/scansioni.tsv) · [160 fasi e ranghi](evidence/sched01/dom-v1/fasi.tsv) · [Extent del file sintetico](evidence/sched01/dom-v1/estensioni.tsv) · [Riduttore di archivio](evidence/sched01/dom-v1/riduci.py) · [Manifesto](evidence/sched01/dom-v1/manifest.json) · [SHA-256](evidence/sched01/dom-v1/SHA256SUMS.txt) · [Riproduzione](sched01-domanda.md#riproduzione)

## Dove si interrompe la propagazione della priorità? {#dep}

**Addendum DEP · R1, R3 e R6, dal quaderno 6479951.** La priorità I/O può rimanere nel BIO anche quando il lavoro cambia esecutore. Può cambiare prima che il BIO nasca, se scrive il flusher o il journal. E può restare presente come numero, incidere sulla fusione delle richieste e perdere significato per il loro ordine di servizio. Nessuna di queste osservazioni quantifica da sola capacità recuperabile.

| Per seguire la dipendenza | Risultato che modifica il confronto |
|---|---|
| [Mappa di undici percorsi, DEP-01–12 e diagnostica](sched01-dipendenze.md) | Tenere distinte l'identità di chi attende e quella di chi può completare. Riutilizzare le sonde disponibili prima di proporre altre misure |
| [RT-mutex, Binder, code di lavoro e precedenti esterni](sched01-propagazione.md) | Una catena PI richiede una dipendenza riconosciuta. Il peso di un task ordinario non attraversa automaticamente una coda |
| [Priorità, merge e barriera RAID1](sched01-raid.md) | Previsione NONE per i BIO dati del check sano. **17 fusioni in 43.161 letture MD** nelle finestre ReadyMedia RC25. Ignoto il numero delle fusioni impedite |
| [ext4, JBD2 e writeback](sched01-filesystem.md) | Una transazione o una conversione differita può trattenere più operazioni. Seguire il rilascio fino al consumatore |
| [CESA, Ethernet, SATA e XOR](sched01-completamenti.md) | La priorità del contesto di completamento è distinta dall'ordine nella coda del dispositivo |

**Dati aggiunti, edizione dep-v1.** [Configurazione e simboli 96](evidence/sched01/dep-v1/config.tsv) · [Ruoli nel preflight](evidence/sched01/dep-v1/ruoli.tsv) · [ReadyMedia sul NAS](evidence/sched01/dep-v1/media.tsv) · [Lettori ARM926](evidence/sched01/dep-v1/lettori.tsv) · [Propagazione con debugger](evidence/sched01/dep-v1/gdb.tsv) · [Adiacenza QK-01](evidence/sched01/dep-v1/adiacenza.tsv) · [Manifesto e trasformazioni](evidence/sched01/dep-v1/manifest.json) · [SHA-256](evidence/sched01/dep-v1/SHA256SUMS.txt).

La verifica seguente riconta le letture dalle due serie separate, controlla il bilancio di ogni finestra e verifica le fonti Git da un clone con le revisioni indicate, compresi i tag di archivio per MEM-01 e integrazione 1.91. Il controllo dei soli estratti è possibile senza rete con `sha256sum -c SHA256SUMS.txt` e la parte Python precedente al ciclo sulle fonti. I log completi e i binari ARM richiedono il deposito privato. Gli allegati iniziali v1 restano immutati.

```sh
(
cd wiki/docs/testing/evidence/sched01/dep-v1 || exit 1
sha256sum -c SHA256SUMS.txt || exit 1
python3 - <<'PY'
import csv, hashlib, json, subprocess
for file in ("media.tsv", "lettori.tsv"):
    with open(file, encoding="utf-8") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    for row in rows:
        reads, merges, sectors, a, ma, sa, b, mb, sb = map(int, list(row.values())[-9:])
        if reads != a+b+ma+mb or sectors != sa+sb or merges:
            raise SystemExit(row)
    print(file, len(rows), sum(int(r["md_letture"]) for r in rows),
          sum(int(r["a_merge"])+int(r["b_merge"]) for r in rows))
for source in json.load(open("manifest.json", encoding="utf-8"))["sources"]:
    blob = source["commit"] + ":" + source["path"]
    if hashlib.sha256(subprocess.check_output(["git", "show", blob])).hexdigest() != source["sha256"]:
        raise SystemExit(blob)
PY
)
```

## Quali domande possono cambiare la decisione?

| Filone | Domanda discriminante | Quando fermarsi |
|---|---|---|
| [R1 · Domanda computazionale](sched01-servizi.md#domanda) | Chi è pronto e quanto tarda a ricevere il core? | Se il segnale scambia il worker MD per un cliente, tenerlo diagnostico |
| [R2 · Distribuzione temporale](sched01-ritmo.md#ritmo) | Lo stesso lavoro distribuito meglio attenua le pause? | Se il vantaggio si perde a pari avanzamento o nel drenaggio |
| [R3 · Dipendenze](sched01-servizi.md#dipendenze) | Quale completamento sblocca il servizio? | Se la regolazione allunga la barriera, anticipare il controllo all'ammissione |
| [R4 · Capacità utile](sched01-ritmo.md#costo) | Quale operazione si può eliminare a parità di funzionalità? | Se i cicli ricompaiono altrove o il vantaggio è solo un ritorno anticipato |
| [R5 · Endpoint](sched01-ritmo.md#endpoint) | Il NAS può assorbire ritmi diversi senza modificare i client? | Se serve configurare il peer o manca trasferibilità a un profilo indipendente |
| [R6 · Avanzamento minimo](sched01-servizi.md#politica) | Quale arretrato cresce a domanda continua? | Se la soluzione protegge un servizio bloccando un altro lavoro ammissibile |
| [R7 · Sistemi embedded e spaziali](sched01-confronti.md) | Quale limite resta utile dopo un ritardo o un ciclo mancato? | Se ci si affida a parallelismo o garanzie temporali assenti sul NAS |

### Che cosa offre già Revival?

Le [classi P0–P5 e il contratto firmato](sched01-servizi.md#contratto) coprono responsabilità diverse. Esistono due classi operative di lancio, un confine selettivo per lo scanner, telemetria, ammissione della manutenzione e gestione dei rinvii. Il confronto con `ad9648d` trova **15 file identici** nei due riferimenti, fra cui il verificatore, i due launcher, le patch Media, l'osservatore e il gestore della manutenzione. La verifica riguarda i file elencati due volte nel manifesto. Non attesta i pacchetti installati né l'identità di tutto il firmware.

Il primo candidato al riuso è il confine fra richiesta del pacchetto e autorità del sistema. Un'applicazione può dichiarare un lavoro differibile ammesso dal profilo. Il firmware conserva il controllo di priorità, integrità, isolamento e risorse. Se un worker alterna compiti ordinari e differibili, va identificato il confine fra operazioni prima di assegnargli una politica globale.

## Quando una priorità più bassa aiuta entrambi?

Nella [prova ARM926](https://github.com/LoreXaI/Revival-OS/blob/c2d0cab/docs/evidence/storage-native/application-ioprio.md) con coda media di circa 25 sul membro, passando il fondo da BE a IDLE il p95 del lettore periodico scende da 395,27 a 66,43 ms. La banda totale rimane vicina a 0,82 MiB/s. A dose fissa di 1.024 letture di fondo, con lettore continuo la durata sale da 3,97–3,98 a 10,65–10,95 s. Il banco dimostra la possibilità di ripartire capacità.

Sul [TS-419P+ storico RC25](https://github.com/LoreXaI/Revival-OS/blob/c2d0cab/docs/evidence/storage-native/readymedia-ioprio-physical.md), ReadyMedia 1.3.3 con adapter sul figlio scanner prima di SQLite, CPU attiva 91,4–94,2% e profondità media per membro fino a 0,292. I picchi brevi restano possibili. Tutti i 1.374 Range sulle 25 finestre hanno dato HTTP 206 e contenuto atteso, 1.016 durante la scansione. Solo le coppie con streaming e scanner entrano nel confronto seguente. La variabile era la classe **I/O**, distinta dalla modifica del nice.

| Range per sessione | Coppie ordinaria → IDLE | p95 mediano ms | p99 mediano ms | Durata scanner mediana s | p95 in calo | p95 e durata entrambi in calo |
|---|---:|---|---|---|---:|---:|
| 52 | 4 | 107,3 → 99,0 | 113,6 → 135,4 | 21,52 → 26,16 | 3/4 | 1/4 |
| 150 | 2 | 135,6 → 126,6 | 175,2 → 140,8 | 29,52 → 31,41 | 2/2 | 1/2 |

**Rilettura per coppia.** Nella seconda breve il p95 cala di appena 0,2 ms e lo scanner impiega 5,02 s in più. Nella quarta peggiorano entrambi. Nella sesta, lunga, scendono di 14,3 ms e 0,86 s. Nelle brevi p99 equivale al massimo. Nelle lunghe p50 sale da 68,9 a 72,2 ms. Le ultime due colonne sono conteggi descrittivi ricavati a posteriori dalle cifre arrotondate, senza soglia di significatività. Tenere separati i due carichi. **Resta il riferimento I/O ordinario.** Una riapertura richiede evidenza che il lettore attenda proprio la coda governata e che il fondo rispetti il suo termine.

## Come distinguere le tre architetture?

Il confronto utile parte dal sistema invariato, poi dalla migliore combinazione locale fissa già verificata. Se in futuro una correzione MD o una riduzione delle copie supera la propria qualifica, diventa parte del secondo riferimento. Misurare il vantaggio **aggiuntivo** del coordinamento. In [ML-02](https://github.com/LoreXaI/Revival-OS/blob/6e61704/wiki/docs/testing/laboratorio.md) il risparmio CPU simulato dello 0,524% su cinque carichi nuovi era accompagnato dalla violazione del vincolo di durata in validazione. Resta il fisso 64/64/64 in quel confronto.

| Architettura aperta | Informazione e decisione | Risultato che la favorirebbe | Rischio da provocare |
|---|---|---|---|
| Centralizzata | Un componente confronta domanda, età dei lavori e risorse, poi assegna budget | Risolve un conflitto fra produttori invisibile osservandoli separatamente | Campione stantio, ritardo di pubblicazione, arresto del coordinatore, costo del risveglio sul solo core |
| Distribuita | Ogni produttore applica regole native vicino alle sue code | Ottiene lo stesso risultato con minore CPU e senza comunicazione per richiesta | Due produttori giudicano libero lo stesso margine e ripartono insieme |
| Ibrida | Politica lenta per ammissione e debito, limiti veloci locali per lotti e completamenti | Anche dopo il miglior controllo locale riduce i rinvii lunghi sotto interferenza senza penalizzare i picchi brevi | Il controllo lento e quello locale correggono due volte lo stesso scostamento, oscillano o si aspettano a vicenda |

**Prima prova discriminante da progettare.** Confrontare check esplicito isolato, servizio isolato e check con SMB cifrato da RAM, poi aggiungere un lettore NFS. Variare la fase dei client a dose costante. Separatamente considerare scanner già ammesso e arrivo successivo del lettore HTTP. Preservare i lock e i veti reali. Confrontare carico sostenuto, breve stallo e rientro. Se l'interazione sparisce sfasando i produttori, confrontare anche un semplice sfasamento fisso. Se persiste solo con disco lento, seguire i completamenti prima di attribuirla alla CPU.

**Criteri da congelare prima di un mandato di prova.**

1. Fissare build, domanda per servizio, integrità, termine di manutenzione, costo massimo dell'osservazione, tolleranze e ripiego. Stimare la dispersione dal riferimento ripetuto e invertire gli ordini. Riservare un carico e una fase indipendenti. Escludere errori di contenuto, finestre incomplete e disallineamenti di clock per le sole inferenze coinvolte. Conservare tutti i veti e gli esiti negativi.
2. Registrare prima consegna, pause ai medesimi traguardi in byte, distribuzione delle latenze con numerosità, CPU per lavoro utile, RAM di picco e trattenuta, avanzamento per ogni servizio, età dell'arretrato e tempo fino all'ultimo completamento. Contare rinvii, risvegli vuoti e costo dei controlli. Tenere distinti completamento applicativo, rilascio delle risorse e ritorno al riposo.
3. Richiedere almeno un miglioramento oltre la dispersione senza violazioni degli altri vincoli. Se cambia solo chi aspetta, descrivere una scelta di servizio. Se diminuiscono i cicli globali sul medesimo lavoro, verificare che la capacità liberata serva davvero un concorrente. Ripetere il confronto togliendo il coordinatore e mantenendo le ottimizzazioni locali.
4. A parità di esito preferire la soluzione con meno stato, risvegli e dipendenze. Con campioni mancanti o vecchi, arresto o errore di un produttore, conservare le protezioni native, il rilascio del lavoro impegnato e l'autorità dei gestori esistenti. Nessuna promozione automatica.

## Come aggiungere i riscontri di A e B?

Partire dai risultati autorizzati di **96 ordinaria**. B conserva l'esclusiva sul banco. A può verificare la copertura diagnostica già predisposta rispetto alla domanda residua. Il quaderno non avvia prove né richiede nuovo firmware.

| Se i dati già raccolti mostrano… | Aggiornamento utile | Lacuna da lasciare esplicita |
|---|---|---|
| Check, progresso e pause applicative contemporanei | Annotare velocità configurata ed effettiva, fase e consegne su intervalli comuni con controlli isolati | Una correlazione temporale non separa attesa per velocità, dispositivo e core. Prima di proporre altre sonde verificare [S5 e S7](https://github.com/LoreXaI/Revival-OS/blob/c20d25e/kernel/phy01/s5.md) e i clock |
| Pausa senza ritrasmissione | Confrontare prima consegna, stessa quantità di dati e massimo tra consegne | Se manca la produzione interna del messaggio, lasciare aperto il tratto applicativo |
| Classe applicativa dichiarata | Conservare versione del pacchetto, profilo, task, fase e priorità se disponibili | Bundle ammesso, marcatore e priorità effettiva sono verifiche distinte |

Per ogni contributo annotare filone, commit e configurazione, origine fisica/guest/modello, domanda, previsione anteriore o analisi retrospettiva, controllo, estremi e unità, esito anche negativo, incertezza, fonte immutabile e decisione che cambierebbe. Allegare solo estratti anonimizzati. C mantiene il quaderno sul ramo. L'eventuale trasferimento delle conoscenze consolidate al registro di main resta successivo alla revisione autorizzata.

## Prove e riproduzione del primo quaderno {#prove}

[Sei coppie ReadyMedia](evidence/sched01/v1/coppie.tsv) · [Estratto dalle tabelle originali](evidence/sched01/v1/estratto.tsv) · [Manifesto, commit e trasformazioni](evidence/sched01/v1/manifest.json) · [SHA-256](evidence/sched01/v1/SHA256SUMS.txt)

Sono riduzioni di risultati versionati. Il registro del [laboratorio](https://github.com/LoreXaI/Revival-OS/tree/fa55848/wiki/docs/testing) distingue [SIM-08](https://github.com/LoreXaI/Revival-OS/blob/fa55848/wiki/docs/testing/sim08.md), [MEM-04B](https://github.com/LoreXaI/Revival-OS/blob/fa55848/wiki/docs/testing/mem04b.md), [replay TCP](https://github.com/LoreXaI/Revival-OS/blob/fa55848/wiki/docs/testing/tcp-replay.md) e [PHY-01](https://github.com/LoreXaI/Revival-OS/blob/fa55848/wiki/docs/testing/phy01.md). Nessuna nuova esecuzione dei banchi. Per ricostruire i conteggi sottrarre B ordinaria da C IDLE nelle due colonne per ogni coppia indicata. Contare per taglia le righe con delta p95 negativo e quelle con entrambi i delta negativi.

Nella directory degli allegati del sito basta `sha256sum -c SHA256SUMS.txt`. Per verificare anche la provenienza dalla radice di un clone che contenga i cinque commit indicati, utilizzare Python 3 e Git.

```sh
(
cd wiki/docs/testing/evidence/sched01/v1 || exit 1
sha256sum -c SHA256SUMS.txt || exit 1
python3 - <<'PY'
import csv, hashlib, json, subprocess
records = json.load(open("manifest.json", encoding="utf-8"))["sources"]
texts = {}
for r in records:
    ref, path = r["commit"], r["path"]
    data = subprocess.check_output(["git", "show", ref + ":" + path])
    if hashlib.sha256(data).hexdigest() != r["sha256"]:
        raise SystemExit(path)
    if path.endswith(".md"):
        texts[ref[:7], path] = data.decode().splitlines()
for r in csv.DictReader(open("estratto.tsv", encoding="utf-8"), delimiter="\t"):
    if texts[r["commit"], r["file"]][int(r["riga"])-1] != r["testo"]:
        raise SystemExit(r["file"])
print(len(records), "fonti verificate")
PY
)
```
