# ML-02 · piano dei carichi sintetici

**Registrazione prima del replay.** Congelato [workloads.py](workloads.py) con SHA-256 `97c469334223a6d59ac47eabe3eeaa07417fd723083340b53dc029176b5c1637`. Ogni riga offre una coppia di finestre distinte. La prima, `prefix`, usa C2 di riferimento ed è la sola fonte di osservazioni per una successiva decisione statica. La seconda, `events`, alimenta in modo identico ogni configurazione. Il modello non può usare nome, famiglia, seme, fase, costo, regime, tipo di servizio, fonte, tempi residui o informazioni future. Tutti gli arrivi sono imposti dall'esterno. Nessun episodio è un'etichetta fisica.

## Piano e separazione

I nomi indicano profili di domanda sintetici. Le direzioni riflettono il punto di vista del NAS. Il periodo è in µs. TX e RX indicano minimo e massimo per lotto, prima dell'eventuale suddivisione in microgruppi dei peer. Costo indica la colonna di `profiles/costs.json` nel simulatore congelato.

| Split | Famiglia | Profilo | Costo | Lotti | Periodo | TX | RX |
|---|---|---|---|---:|---:|---:|---:|
| train | intermittent | light | low | 3 | 3000 | 1–4 | 1–2 |
| train | tx | tx-sustained | mid | 5 | 1200 | 64–128 | 4–8 |
| train | tx | tx-stairs | high | 6 | 1300 | 8–129 | 5–15 |
| train | rx | rx-sustained | high | 5 | 1050 | 8–12 | 48–112 |
| train | duplex | duplex | mid | 4 | 1000 | 32–80 | 48–81 |
| train | storage | raid-check | mid | 4 | 1100 | 48–65 | 10–14 |
| train | storage | sata-overlap | high | 4 | 950 | 63–96 | 39–42 |
| train | memory | refill-debt | high | 4 | 1200 | 23–80 | 48–80 |
| train | memory | refill-oom | mid | 4 | 1100 | 8–64 | 31–80 |
| validation | nfs | nfs-capped | mid | 4 | 976,562 | 8 | 2 |
| validation | nfs | nfs-free | high | 4 | 950 | 72–104 | 12–16 |
| validation | stream | dlna | low | 4 | 4000 | 16–24 | 2–3 |
| validation | pulsed | tx-burst | high | 5 | 1900 | 8–159 | 4–40 |
| test | encrypted | smb-software | high | 3 | 4975,446 | 12 | 3 |
| test | encrypted | smb-cesa | high | 3 | 2498,527 | 12 | 3 |
| test | peers | rtorrent | high | 4 | 1500 | 88–128 | 48–80 |
| test | peers | amule | mid | 4 | 1400 | 32–64 | 64–112 |
| test | switch | transition | high | 6 | 1300 | 2–128 | 1–112 |

I 18 profili appartengono a 12 famiglie. Le configurazioni di una stessa famiglia restano nello stesso gruppo.
Il caso di validazione `pulsed` alterna lotti grandi e piccoli contro traffico RX concorrente. Il gruppo di training `tx` contiene invece trasmissione continua e rampa crescente. Il gruppo `switch` riservato passa da quiete a TX intenso e quindi a RX intenso. Le famiglie escluse valutano la trasferibilità a regimi mai usati in sviluppo. Il numero di confronti tra configurazioni non aumenta quello delle tracce indipendenti.

La coppia di semi della riga i, partendo da zero, è `7201 + 2i` e `7202 + 2i`. Jitter comune di lotto da 0 a 3999 ns e ulteriore ritardo TX da 0 a 2999 ns. Le due finestre conservano gli stessi volumi, costo e condizioni iniziali, variando il jitter. Ogni episodio riparte da uno stato pulito. Nessuna osservazione dal test entra nella scelta degli scenari o delle soglie.

## Unità e limiti

- Un descrittore TX e un frame RX valgono per ipotesi 1024 B ciascuno. `tx_bytes` e `rx_bytes` sono la domanda totale della finestra. Nessuna stima di TSO, GRO, framing o dimensioni sul cavo. L'orizzonte è il numero di lotti per periodo. Per NFS limitato è arrotondato a 3.906.250 ns, con 32 KiB TX complessivi, cioè 8 MiB/s. NFS libero è un profilo senza limite applicativo esplicito.
- La sorgente `sata` rappresenta completion esterne su due porte PCIe. Il check alterna sei eventi per lotto. `sata-overlap` concentra le coppie a 250/251 e 399/401 µs. L'ipotesi riguarda la competizione per CPU e IRQ. Non include contesa sul bus, Linux MD o accessi fisici.
- Il debito iniziale di 64 slot lascia 64 slot RX disponibili prima del primo lotto da 48. L'errore sintetico di allocazione nella seconda prova memoria riguarda il primo tentativo del primo poll, con 20 posizioni inizialmente vuote. Il primo RX precede di almeno 650 µs il primo TX. Una IRQ successiva permette di riprendere il refill prima dei 100 ms del timer. La prova non attende la scadenza del timer e non rappresenta una misura Linux di pressione RAM.
- rTorrent e aMule ripartiscono ogni lotto su otto o sedici sorgenti con slittamenti da 0 a 119.999 ns. L'aggregazione avviene sulla coda comune. Mancano socket distinti, protocolli P2P, gestione codec e retroazione TCP.

## SMB riservato

Il file `production.json` viene verificato tramite SHA-256 `8c2d1fe0d72ec76c0b4db1efd53095bd643608d9e86c708925cd3d4d0265a493` e commit della sorgente s12 `389ded37b221669903200be7f369efce8482325c`. Solo le tre coppie a parità di lavoro forniscono parametri di sensibilità. La diagnostica s13 resta separata. Il tempo attivo è la somma delle durate dei GET nel clock client. Il servizio usa la CPU worker osservata sulla finestra. Si prende la mediana di ogni misura sui tre bracci omologhi e si moltiplica per 12.288 / 50.331.648 con arrotondamento al ns. Il modello comprime la READ da 120 KiB in un decimo di lavoro per poter offrire tre lotti entro 20 ms. Il settore da 12 KiB è un artificio di scala. Non predice il provider per una READ reale di quella taglia.

L'evento `app` usa 12.288 B. La chiave `app_ns` indica 1.721.191 ns per il software e 754.395 ns per lo scenario CESA. Per riusare il servizio K5 impostare `m.cost["software"] = round(app_ns * 8388608 / 12288)` in entrambi i casi prima di chiamare `run`. Questa carica sostituisce il costo applicativo precedente. Nessuna somma dei tempi del thread o del GET. Il TX viene offerto dopo il servizio nominale più 200 µs e jitter. I tempi applicativi sono forzati nello stesso scenario degli arrivi MAC. Manca una misura della fase reale fra produzione e TX. La simulazione non ricostruisce motore CESA, richieste crittografiche, attese né IRQ del blocco hardware.
