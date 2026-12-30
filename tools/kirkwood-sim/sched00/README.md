# SCHED-00 · Quanto lavoro cade dentro la lettura?

Riferimento 1.91 a `4734d02`, kernel 6.12.119. Profilo esplicito, senza
modifiche ai coefficienti precedenti. Da `tools/kirkwood-sim` con Python 3.11+
eseguire in locale, senza accessi al banco o alla rete

```sh
python3 -B -m sched00.replay | cmp - sched00/results.json
python3 -B -m unittest sched00.test_replay
python3 -B sched00/identity/verify.py
```

L'ultimo controllo richiede anche le revisioni Git archiviate. Vedi
[identità](identity/README.md) e [previsione per B](FORECAST.md).
Il replay delle misure usa soltanto l'estratto pubblico e il
[profilo RAID1-OPT-02](../raid1_opt02/README.md). La verifica del bilancio
settori respinge anche un solo settore mancante.

## Condizioni e costi

* `physical` tiene distinti due GET CTR e un check isolato U-02.
  Le letture sono 49 MiB da RAM in sette consegne per GET, QD1.
  `constant_cost` sottrae al secondo di CPU il prodotto del costo medio
  globale del check per la velocità **effettiva**. La divisione per il
  tempo del worker per MiB è un tetto ottimistico condizionale. Ignora
  sovraccarichi esterni al worker e limiti di servizio. Gli estremi usano
  gli otto intervalli dello stesso check. La varianza fra boot resta ignota.
* `sim08` riusa pacing e carry su 8.191 blocchi da 64 KiB. Servizio
  equivalente 76,580 MiB/s troncato al KiB/s, nessun secondo addebito CPU.
  Profondità simulate 4 e 31 distinte dalla soglia 0009. Limite None
  pari a 200000 KiB/s. Native, smooth (calcolo fine e attesa di 100 ms)
  e credito frazionario. Le finestre di 100 ms iniziano ogni 10 ms dopo
  il primo secondo e terminano prima della fine del check. Sono correlate.
  Picco mobile su tutto il check. Si contano le attese del modello, non
  i risvegli effettivi. Nessun produttore concorrente o retroazione.
* `guest` contiene quattro avvii. Prime due serie inverse da 12 fasi.
  Le altre due, da tre fasi ciascuna, sono una controprova successiva
  sulla posizione della lettura a 32 MiB/s nominali. Le 64 letture
  O_DIRECT da 128 KiB includono la verifica dei byte. Dopo ogni consegna
  con check si legge lo stato. I ranghi 32, 61, 64 e 64 esprimono p50,
  p95, p99 e massimo in ms. La durata del lettore somma gli intervalli
  dal primo invio, la durata congiunta comprende il ritardo iniziale (anche nel controllo) e
  il ritorno a idle campionato con usleep(10000). I tick comprendono
  anche lettore, verifiche e osservatore. Il costo per MiB divide per
  la dose logica di manutenzione e resta nullo in assenza del check.
  `cap=0` è il controllo senza manutenzione, `phase=-1` il check solo.
* `mirror_equivalent_MiB` separa prima, durante e dopo il lettore.
  Si sottraggono 16.384 settori ordinari dal delta aggregato dei due
  membri nella finestra centrale e si divide ciascuna fase per 4.096.
  Gli estremi sono sequenziali e contano completamenti anche disallineati
  dei membri. Il contatore non localizza il confronto in raid1d.
  Nessuna deduzione sulle attese di velocità da un singolo zero.
* `retrospective` usa il regolatore originale SIM-08, ruota dei timer
  attiva, 31 posti e 262.016 settori. Servizio mediano dei due check
  LDMIA-U da 130.944 settori di RAID1-OPT-02, troncato al KiB/s.
  Errore = 100 × (previsto / osservato − 1). Il confronto è retrospettivo.
  Errore CPU in tick se si conserva il costo libero dello stesso boot.

## Rigenerazione dell'estratto

Servono il deposito privato di C e gli oggetti Git citati in extract.py.
I quattro nomi sono forward, reverse, phase2, phase3. Le console integrali
restano private. L'ingresso first è un tentativo escluso prima della
creazione del guest per un percorso errato nell'archivio Git.

```sh
python3 -B -m sched00.extract "$D" | cmp - sched00/samples.json
```

Solo per una ripetizione autorizzata del guest a PC libero, usare il layout
del laboratorio di RAID1-OPT-02, una directory nuova e pexpect.
Il lanciatore riprende via Git il [banco originale](https://github.com/LoreXaI/Revival-OS/tree/11f62d77d875f4bd9d5f309120771cd2bef9480f/tools/raid1-opt-02/guest).
Conserva i digest originali di zImage, modulo U, root, DTB e QEMU.
Le variazioni sono nella misura, nelle fasi e nelle partizioni sintetiche
da 128 MiB. Le immagini sono temporanee. Nessun dispositivo host passato
al guest, nessuna rete. I tempi delle nuove console possono differire.

```sh
set -eu
i=0
for name in forward reverse phase2 phase3; do
    nice -n 19 "$LAB/smb-191-server/env/bin/python" -B -m sched00.guest "$LAB" "$NEW/$name" "$i"
    i=$((i+1))
done
python3 -B -m sched00.extract "$NEW" > "$NEW/samples.json"
```

Il modello e i controlli si possono importare con `from sched00.replay import report`
passando il dizionario dei nuovi campioni. Nessuna sostituzione automatica del riferimento.
