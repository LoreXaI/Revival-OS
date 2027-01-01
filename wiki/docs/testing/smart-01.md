# SMART-01 · Perché la ventola resta al massimo durante un autotest?

**1.91 H3, p1 `bfbc1f3f`.** Un disco può essere impegnato nel test SMART esteso
con i contatori di I/O host fermi. La pubblicazione recente di Health può
contenere una temperatura scaduta. Il raffreddamento al massimo è in quel caso
il ripiego previsto. Lasciarlo intervenire e verificare separatamente il sensore,
l'età della misura per baia, l'esito del test e lo stato della ventola.

L'esperimento locale `experimental/smart-01` parte da `0e5b5064`.
Le modifiche sono offline, separate da [OPT-03](opt-03.md), dalla
sonda energetica OPT-04 e dalla [candidata](h3-191.md). Il riferimento
del metodo è [main](https://github.com/LoreXaI/Revival-OS/blob/cde24dfb2c6046bbd2210ba141eaf0aff283e4ce/wiki/docs/testing/metodo-laboratorio.md).

## Cosa spiega il comportamento sul primo disco?

Nelle sei ricevute di B il ruolo 0 è in rotazione durante il test, con
`refresh=maintenance`. Il ruolo 1 risulta in standby. Nessuna variazione
dei contatori di I/O a blocchi considerati. La manutenzione riserva il volume,
il campionatore C passa alla shell completa e il ramo ordinario rinvia la
lettura SMART se manca attività host. La riserva esclude la deroga per quiete.
Il consumatore richiede una consegna entro 75 s e sul disco in rotazione una
temperatura di età massima 300 s in assenza della deroga.

| Campione | Età alla pubblicazione termica | Età al controllo | PIC | Richiesta |
|---|---:|---:|---|---|
| 04 | 5.473 s | 5.482 s | Ignoto, ultimo normale | full submitted |
| 05 | 5.784 s | 5.787 s | Ignoto, ultimo normale | full submitted |
| 06 | 6.088 s | 6.097 s | Normale | full submitted |

I primi tre campioni non includevano il record termico per membro.
Negli ultimi tre mancano sia `quiet_until` sia richieste aggiuntive di
raffreddamento storage. Con la curva predefinita e PIC normale il replay
dei lettori termici restituisce `full` con i record scaduti e `medium`
ipotizzando una nuova misura a 33/27 °C e partenza da medium. Il ripiego
è dunque sufficiente a spiegare i campioni. Mancano velocità effettiva in
RPM e un tracciato completo delle decisioni. Il rientro reale ha isteresi.

I primi due intervalli contano 717 tick a 100 Hz per 38 sonde di Health
in 615 s fra le sue pubblicazioni, con 614,13 s fra le osservazioni di sistema.
Media 188,68 ms CPU, pari all'1,17% del core. Nei cinque intervalli risultano
1.777 tick per 94 sonde in 1.554 s Health, media 189,04 ms, 1,14% del core.
Le osservazioni di sistema coprono 1.537,59 s. Nessun risveglio aggiuntivo
registrato e nessuna acquisizione SMART di Health. Manutenzione separata.
Il simulatore Kirkwood, commit `3a420b57`, distingue attività interna,
manutenzione MD, I/O host, quiete, standby e incertezza.

## Quali modifiche confrontare?

- **SMART-01A**, `45d039fa`. Il manutentore pubblica un dato volatile dopo
  avvio confermato oppure dopo un controllo valido dello stato in corso.
  L'avvio da solo non produce alcuna temperatura. Il campione 194 richiede
  un formato riconosciuto e univoco. Health può restituire il codice di
  avanzamento a scopo informativo. Nessuna chiusura del test da cache.
  Il timestamp termico rimane separato da SMART completo, capacità e
  protezioni. Le verifiche comprendono boot, generazione, mount, risorse,
  ruolo, identificativo, sequenze e chiave del tentativo. I dati risiedono
  in RAM e passano fra produttori sotto il lock RAID.
- **SMART-01B**, `2cb8490c` e correzioni fino a `5363df02`. A 210 s il
  ramo termico rinnova con un'acquisizione completa protetta quando manca
  una temperatura recente utilizzabile. Restano le precedenze per caldo,
  timeout, ripresa e guasti. Si controllano potenza e runtime PM. Una
  diagnosi incompleta non può rinviare la lettura. I 375 s limitano la
  prova di attività del lavoro, mai la temperatura. Nessuna nuova sonda
  periodica dedicata. L'altro membro conserva le normali verifiche passive.
- **OPT-04** resta separata. Il costo della sonda è un margine lordo.
  Nessuna sostituzione di smartctl nelle acquisizioni SMART effettive.

### La condivisione basta?

Simulazione con prima lettura valida, test freddo, zero I/O host, 30
sfasamenti interi per ciascun ruolo, sei intervalli, esecuzione istantanea
e manutentore per primo nelle coincidenze. Conteggio a risoluzione di un
secondo. Si contano i CDB delle sole acquisizioni, esclusi avvio, conclusione
e controlli passivi ordinari.

| Politica | Fasi oltre 300 s per ruolo | Massima età osservabile | CDB in 1.800 s |
|---|---:|---:|---:|
| Riferimento | 30/30 | 1.800 s | 30 |
| A | 28/30 | 328 s | 30 |
| A+B | 0/30 | 238 s | 72 |

Aggiungere `-A` al controllo del manutentore e `-c` a quello di Health
conserva rispettivamente 5 e 7 CDB nel dispositivo sintetico. La continuità
richiede fino a sei letture Health aggiuntive in questa geometria.
Nessun dato `running` di Health aveva meno di 15 s al controllo successivo
del manutentore nelle fasi regolari. Si conserva quindi la conferma autonoma.
Con periodo 320 s la massima età simulata con A+B resta 238 s. Saltando il
controllo a 600 s si arriva a 389 s e si perde la continuità. Il controllo
deve mantenere il ripiego. Il modello non stima tempi CPU, RPM o probabilità
delle fasi. Le 540 combinazioni includono i controlli negativi.

## Come riprodurre le prove?

Dalla radice del worktree, con BusyBox e toolchain del laboratorio,
a priorità 19 e senza accesso al NAS.

```sh
python3 -B tools/smart-01/deadlines.py
cd buildroot/full-system
python3 -B storage-health-native/test-thermal.py
python3 -B test-storage-health.py
python3 -B storage-maintenance/test-observation.py
python3 -B storage-maintenance/test-scheduler.py
cd ../thermal-autonomy
python3 -B test-fan-sensors.py --shell busybox sh
python3 -B test-fan-standby.py --shell busybox sh
python3 -B test-adaptive-fan.py
```

La fixture del campionatore esercita C host e shell BusyBox su entrambi i
ruoli, con timer ATA di 60 minuti simulato. Copre scadenza a 301 s, perdita
del produttore, identità, record malformati, accesso FIFO, caldo, errore,
diagnostica incompleta, cambio PM e mancato rinnovo. La prova supplementare
sul ruolo 1 verifica la perdita PM anche con offerta recente.
Il test di generazione di Storage Protection è passato su host e ARM user
con le librerie della p1 fornite a QEMU mediante `-L`.

Per le prove private usare in radice la directory `out` del laboratorio
come `LAB`, una destinazione nuova `TRIAL` e un'altra `REVIEW`. Servono
i prerequisiti del guest BBL-02, il compilatore ARM in `CC`, l'oggetto
Git `57502cc2` e le sei ricevute originali di B.

```sh
python3 -B tools/smart-01/evidence.py "$LAB/lab-results/diag-v3-final/b/smart-monitor"
python3 -B tools/smart-01/arm.py "$LAB" "$TRIAL"
python3 -B tools/smart-01/stage.py "$TRIAL" "$REVIEW"
```

Il guest ARM926 avvia la p1 di riferimento su VersatilePB e prova le funzioni
estratte, con smartctl della p1 e risposte SAT sintetiche su file regolari.
Sono verificati entrambi i ruoli, avanzamento, temperatura, mount cambiato,
scadenza e identità dei tre originali. Due prove iniziali prive dello script
della fixture si sono fermate prima dell'esecuzione. Il kit di prova ARM
contiene simulazioni e resta escluso dal banco.

## Quando proporre il secondo membro?

Prima revisione di A sugli script, poi B verifica il ripristino separatamente.
Il pacchetto di revisione contiene solo tre coppie di script. I 24 tagli
modellati verificano le identità in ordine inverso e la prova negativa
rifiuta il pacchetto precedente. Restano da qualificare la custodia reale
in RAM, i timeout e la rimozione in caso di interruzione. Nessuna scrittura
su p1. Nessuna attivazione durante un test già avviato.

Ai bordi occorre escludere job, sostituzioni di volume, shutdown e istanze
già aperte dei vecchi script. Verificare anche inode e argomenti, oltre ai
lock di manutenzione o Health e poi RAID. In caso di dubbio mantenere H3.
Misurare separatamente i due cron, la durata fra campioni, il tempo CPU
per ciclo e per turno, le transizioni energetiche e il rientro del ventilatore.
Confermare sul secondo ruolo l'integrità di log, protezioni e completamento.
Nessun riavvio a copertura parziale. Nessuna promozione da questo replay.

[Sei ricevute ridotte](evidence/smart-01/v1/evidence.json) ·
[Fasi e costi](evidence/smart-01/v1/deadlines.json) ·
[Controlli e digest del guest](evidence/smart-01/v1/checks.txt) ·
[Originali e varianti](evidence/smart-01/v1/pins.json) ·
[Manifesto](evidence/smart-01/v1/manifest.json) ·
[Impronte](evidence/smart-01/v1/SHA256SUMS.txt)
