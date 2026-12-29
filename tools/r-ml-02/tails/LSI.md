# Le pause di circa 16 ms corrispondono a un timer LSI?

**La traccia del guest localizza quattro pause, ma non identifica un timer.** Nei quattro avvii di R-ML-02 con [sonde dispatch](../dispatch.py), il percorso E82–83 della lettura ordinaria supera 10 ms in 4 delle 2.048 operazioni. Sono eventi in tre avvii su quattro. Il termine di confronto per il solo driver è 14,835–14,902 ms. La durata della lettura applicativa comprende anche preparazione, risveglio, ritorno e verifica dei dati. I massimi restano nel bilancio.

## Quanto risulta occupato il guest?

E82 precede la consegna al driver SCSI e E83 appartiene al percorso di completamento. E70 registra il task entrante. Il valore 4 identifica idle, il valore 3 raccoglie gli altri task fuori dalle classi nominate. Il tempo attribuito all'idle include eventuali interrupt e periodi senza esecuzione della vCPU. Il clock del guest non quantifica il lavoro fisico del PC.

| Avvio e fase | Lettura da 1 | Settore sul membro 19 | E82–83 µs | Idle sovrapposto µs | Ultimo E70=3 dopo E82 µs | Dall'ultimo E70=4 a E83 µs |
|---|---:|---:|---:|---:|---:|---:|
| C4 start D | 153 | 28674 | 14835 | 14710 | 13895 | 853 |
| LDMIA start B | 151 | 28162 | 14902 | 14775 | 13948 | 869 |
| LDMIA start D | 156 | 29442 | 14878 | 14559 | 13946 | 843 |
| LDMIA return B | 146 | 26882 | 14867 | 14730 | 13950 | 823 |
| LDMIA return D, controllo | 146 | 26882 | 2805 | 2637 | 2588 | 154 |

Il caso LDMIA start D comprende anche un primo passaggio di 188 µs in altro contesto. In tutti e cinque i casi il picco di letture E82 senza E83 è uno nell'intervallo. Resta aperto il lavoro sul controller fuori dalla classe di richieste tracciata, comprese scritture, flush e attività di altri dispositivi.

**Dove cercare prima.** All'emissione di ciascuna delle quattro letture lente, il conteggio cumulativo E82 meno E80 dall'inizio della fase vale 32. Il valore conta altri comandi di lettura osservati, separatamente dalla profondità istantanea e dal numero di unità logiche MD. Il segnale compare anche con latenze brevi. Si osservano 4/72 oltre 10 ms con scarto 32 e 0/1.976 altrove. È una concentrazione rilevata a posteriori, con letture correlate. La lettura 146 nelle due fasi dello stesso avvio LDMIA return mostra la variabilità a parità di settore, numero di lettura, scarto e picco. I due casi appartengono a fasi B e D diverse. Tre punte seguono E41, ritorno dall'attesa del produttore, una segue E40, ingresso nell'attesa. Prima di alterare il credito controllare una possibile emissione accessoria di MD nello stesso momento e la prima fase di ripresa dei thread del PC.

## Quali timer potrebbero intervenire?

Il [runner](../../raid1-opt-01/guest/run.py) usa VersatilePB ARM926, 256 MiB, dispositivi scsi-hd sullo stesso lsi53c895a dedicato alle fixture, immagini raw, senza opzione icount né limiti espliciti di banda. Il binario qemu-system-arm ha SHA256 `d241423572ea719cbb726118a6dbe48c0907069cdc27f72de8befadb05e06441`. I riferimenti QEMU descrivono il tag upstream 10.2.1, senza garanzia di identità delle patch di distribuzione.

- In [lsi53c895a.c](https://github.com/qemu/qemu/blob/v10.2.1/hw/scsi/lsi53c895a.c#L1083-L1121) l'interprete cede dopo [500 istruzioni SCRIPTS](https://github.com/qemu/qemu/blob/v10.2.1/hw/scsi/lsi53c895a.c#L177-L178) per invocazione o oltre otto livelli di rientro. Il timer richiede altri 500 µs virtuali. Un rientro può cancellarlo. [La callback](https://github.com/qemu/qemu/blob/v10.2.1/hw/scsi/lsi53c895a.c#L2226-L2252) riprende lo script. Una scadenza nominale è troppo breve per spiegare 14,9 ms da sola. Per attribuirle la pausa servirebbe una catena di riarmi oppure una scadenza servita in ritardo. I due eventi lsi_scripts_timer_start e lsi_scripts_timer_triggered non riportano l'istanza. Una semplice differenza dei conteggi non misura le attese del membro 19.
- [QEMU_CLOCK_VIRTUAL](https://github.com/qemu/qemu/blob/v10.2.1/util/qemu-timer.c#L581-L592) passa da [cpus_get_virtual_clock](https://github.com/qemu/qemu/blob/v10.2.1/system/cpus.c#L202-L219) al [clock della VM](https://github.com/qemu/qemu/blob/v10.2.1/system/cpu-timers.c#L70-L95) quando l'acceleratore non impone un clock alternativo. Senza conteggio di istruzioni, a VM in marcia, una deselezione sul PC può lasciare avanzare il tempo virtuale. Anche il [contatore SP804 emulato](https://github.com/qemu/qemu/blob/v10.2.1/hw/timer/arm_timer.c#L50-L60) usa [ptimer](https://github.com/qemu/qemu/blob/v10.2.1/hw/core/ptimer.c#L426-L440). La sola durata guest non distingue un'attesa backend, una vCPU pronta ma senza core, un blocco del ciclo principale o una consegna IRQ tardiva.
- Linux 6.12.119 del laboratorio usa PREEMPT_NONE, tick periodico a 100 Hz, HIGH_RES_TIMERS disattivato e SYM53C8XX_2. Dieci ms separano i tick nominali. Una scadenza espressa in jiffies può cadere fra uno e due tick dal campione, ma le fasi E82 modulo 10 ms delle quattro punte sono 4,158, 9,578, 9,744 e 5,579 ms. Il clock di avvio è distinto fra avvii. Per verificare l'aggancio servono i tick effettivi nei rispettivi intervalli. Il [timer del driver](https://github.com/gregkh/linux/blob/v6.12.119/drivers/scsi/sym53c8xx_2/sym_glue.c#L423-L465) si riarma dopo [50 tick](https://github.com/gregkh/linux/blob/v6.12.119/drivers/scsi/sym53c8xx_2/sym_glue.h#L57), ossia 500 ms. Non emerge una sua scadenza a 15 ms per ciascuna lettura.

## Come distinguere le spiegazioni?

1. Verificare che gli eventi dei timer siano disponibili e abilitati sul binario usato. Cercare una punta nello stesso avvio osservato. In assenza di start e triggered nell'intero avvio tracciato, una punta riprodotta esclude quel timer per l'episodio. Un controllo senza punta rimane inconcludente.
2. Separare il ritorno di queuecommand, l'eventuale riprogrammazione della coda, i comandi diversi da READ, i tick e gli aggiornamenti di avanzamento MD. Se i tick continuano e il comando è accettato subito, cercare il ritardo fra emissione, completamento backend, segnalazione e gestione IRQ. Se i tick mancano nell'intervallo, verificare quando riprende la vCPU e se le IRQ guest erano mascherate.
3. Per distinguere l'host, correlare gli estremi con timestamp monotoni di thread vCPU, ciclo principale e backend. Una lunga attesa da eseguibile senza CPU sostiene l'ipotesi di contesa host. Un thread addormentato può attendere I/O o un lock. Il tempo CPU dell'intero processo QEMU confonde i thread. Usare punti di raccordo comuni fra clock, senza sottrarre direttamente timestamp guest e host. Controllare il costo della traccia con repliche indipendenti.
4. Conservare una controprova sulla stessa configurazione con fase del lettore spostata. Se la punta segue il volume di altri comandi e non la posizione nel file, privilegiare il confine di attività MD. Se resta legata alla consegna del backend emulato, tenerla separata dal modello SATA del Kirkwood. Evitare compensazioni nel regolatore prima di questo riscontro.

## Replay senza avvio

Dalla radice del ramo con Python 3, sui campioni canonici del lotto dispatch. L'estratto applica l'associazione per settore e minor di [latency.py](../latency.py) con un solo lettore sincrono. Stampa avvio, fase, ordinale, minor, settore, scarto, durata in µs, picco di letture tracciate e coppie di tempo relativo in µs e classe E70. La partizione 3 aggiunge tre al minor del disco intero.

```sh
python3 -B - wiki/docs/testing/evidence/r-ml-02/v1/pause-samples.json.gz <<'PY'
import gzip, json, sys
from collections import Counter
with gzip.open(sys.argv[1]) as f:
    data = json.load(f)
phases = n = match = slow = 0
for d in data:
    if not d["name"].startswith("dispatch-"):
        continue
    for row in d["records"]:
        if row[0] == "POINT":
            phases += 1
            case, gap, count, pending = row[1], 0, 0, Counter()
            key = None
        if row[0] != "E":
            continue
        t, k, v = map(int, row[1:])
        if k == 80:
            assert key is None
            count += 1
            gap -= 1
            key = v + (3 << 24)
        if k == 82:
            pending[v] += 1
            gap += 1
            if key == v:
                begin, delta, switches, peak = t, gap, [], 0
        if k == 82 and key is not None and pending[key]:
            peak = max(peak, sum(pending.values()))
        if k == 70 and key is not None:
            switches.append((t, v))
        if k == 83:
            assert pending[v] > 0
            pending[v] -= 1
            if key == v:
                n += 1
                match += delta == 32
                us = (t - begin) // 1000
                if us > 10000 or (count == 146 and d["name"] == "dispatch-LDMIA-return"):
                    slow += us > 10000
                    assert delta == 32 and peak == 1
                    print(d["name"], case, count, v >> 24, v & 0xffffff,
                          delta, us, peak,
                          [((a - begin) // 1000, x) for a, x in switches if a >= begin])
                key = None
assert (phases, n, match, slow) == (8, 2048, 72, 4)
PY
```
