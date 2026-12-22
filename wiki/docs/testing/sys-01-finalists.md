# SYS-01 · Quattro modifiche per la 1.91 r5 sperimentale

**La p1 sperimentale `b9f89c0c` riunisce le quattro modifiche in 128 MiB.** Il ramo `experimental/sys01-finalists` deriva dalla [r5 con la sincronizzazione storage](sys-01-functional.md). La p1 ordinaria `f84e7320` rimane il riferimento sul TS-419P+ e l’immagine di ritorno. Il collaudo di questa composizione si svolge offline. L’immagine non è firmata per la distribuzione.

[Distinta dei file](evidence/sys-01-finalists/v1/image.json) · [Verifiche sulla p1](evidence/sys-01-finalists/v1/functional.json) · [Aggiornamento e ritorno](evidence/sys-01-finalists/v1/rescue.json) · [Collaudi](index.md)

## Cosa cambia e cosa abbiamo misurato?

| Modifica | Riscontro precedente | Limite |
|---|---|---|
| [Direct](https://github.com/LoreXaI/Revival-OS/commit/769b514a29772f10c0e1a220c09ee9ec3e485e1d) usa i blocchi TX contigui di [Samba S1](samba-s1.md) e conserva il percorso di copia per gli altri | Sei coppie su H3, 132,67 ms di CPU worker risparmiati per GET da 49 MiB, pari al 6,83% | Il beneficio locale non dimostra un risparmio di CPU globale. |
| [Riuso per messaggio](https://github.com/LoreXaI/Revival-OS/commit/282ca94462f747e663e4ac00993cd810de4311c1) dei socket operativi AF_ALG | Rispetto a direct, 36,33 ms di CPU worker per GET in meno, circa il 2,02% | Analisi supplementare 3+3 dopo veto storage. L’interruzione resta esclusa. Nessun riuso fra messaggi. |
| [Telemetria C](https://github.com/LoreXaI/Revival-OS/commit/363055faf39987328d25b38c507b1c69e7a0949a) legge le cache e compone il JSON. Il piccolo wrapper controlla metodo ed esito | F3 su Samba stock, 20 GET e 8 richieste HTTPS in ordine ABBA. Latenza media da 586,43 a 382,82 ms | Due coppie. Throughput e CPU globale cambiano segno fra gli ordini. Endpoint, accesso, HTTPS e cadenza restano invariati. |
| [Sensori ventola](https://github.com/LoreXaI/Revival-OS/commit/486acd44ad34a3d06246714bf99096542b160069) leggono fino a nove attributi ordinari con la shell. Le tre letture di `sync_action` e `rdN/state` conservano `cat` | In QEMU da 15 a 12 creazioni di task con cache valida e da 31 a 22 al riesame, a parità di cicli completi | Nessun nuovo processo residente. Supervisore r5, curva, cadenza, soglie e isteresi invariati. PIC simulato. |

Il [dataset del simulatore](https://github.com/LoreXaI/Revival-OS/blob/72ab42321263ce3eef423b28fe8081d4aa7fbabb/wiki/docs/testing/eth06.md#le-previsioni-descrivono-le-quattro-finaliste) tiene separati i confronti originali. I risparmi delle due serie Samba hanno denominatori e popolazioni diversi. La prestazione congiunta resta da misurare.

## Cosa succede se un campione ritarda?

Nel [replay storico ARM926](https://github.com/LoreXaI/Revival-OS/blob/f4f1d65c42e7f3d81e6fda787e8acd41bd773411/wiki/docs/testing/evidence/sys-01/thermal-v1/thermal.json) la variante con sensori e supervisione web sperimentali ha completato **60 cicli ventola** in standby. Il campionatore storage ha consegnato 6 richieste su 11. Le 5 contese precedono il lavoro del campionatore. Su 57 consultazioni il quadro aveva al massimo 64 secondi. Nella variante con i soli sensori ottimizzati ci sono state 3 contese su 11, 59 cicli completi e 56 consultazioni. Le due configurazioni sono distinte e il nuovo pacchetto conserva il supervisore originario.

Il test ripete i 57 istanti e poi sospende le pubblicazioni. Un quadro di 75 secondi è accettato. La cache locale di cinque secondi resta valida fino al riesame. Con dati scaduti al riesame il controllo richiede `full`. Anche una prima lettura a 76 secondi, un dato futuro o uno stato sconosciuto portano a `full`. Un guasto PIC, il sensore SoC indisponibile, il RAID degradato e una richiesta esplicita di raffreddamento prevalgono sulla cache valida. Il recupero conserva l’isteresi. Il test intercetta la richiesta di velocità e simula sensori e orologio.

**Qualifica fisica ancora aperta.** Registrare freschezza dei dati, risposta effettiva del PIC e della ventola, mantenimento di standby, comportamento a carico prolungato e recupero secondo la [politica termica](../domains/thermal.md). Verificare insieme avvio dei servizi, Samba cifrato con provider Marvell, dashboard e ritorno alla r5. Le prove precedenti sui singoli componenti restano distinte.

**TODO SCHED-01.** Affrontare la contesa del campionatore storage nella centralizzazione delle osservazioni hardware. Contare tentativi, consegne, motivi di contesa ed età massima dei dati separatamente dai cicli della ventola. Conservare il ripiego su dati scaduti.

[Standby e contese](evidence/sys-01-finalists/v1/standby.json) · [Regressioni](evidence/sys-01-finalists/v1/regression.json)

## Come verificare la composizione e tornare indietro?

La base sorgente è `5344b791`. Due copie della p1, assemblate separatamente sulla root H3 e08, coincidono byte per byte. L’inventario cambia in cinque punti soltanto. Si sostituiscono `tx.so` e il relativo manifesto, il raccoglitore e il wrapper CGI, e `fan-sensors.sh`. Il controllo statico degli avvii verifica anche storage e multimedia. I test ARM926 in modalità utente impiegano gli oggetti estratti dalla stessa immagine. Provano il caricamento di Samba 4.22.11, il GET CGI su dati sintetici, il rifiuto di POST e il percorso termico con la BusyBox di p1.

Il soccorso ARM926 in QEMU prova i due ordini, r5 verso sperimentale e sperimentale verso r5. Ogni direzione comprende installazione e rollback, controllo delle immagini, p2 e GPT invariati, preparazione SWUpdate e formattazione della configurazione Samba autenticata. La fiducia temporanea vale solo nel guest. I dettagli completi richiedono le immagini e le ricevute interne.

Per rimuovere soltanto la termica dal ramo, annullare prima il test aggiuntivo `768feab` e poi `486acd44`. Il sorgente torna a `363055f` per i file eseguibili e di test. Per il ritorno completo su immagine il riferimento è la p1 r5 `f84e7320`. La prova di inversione dei quattro commit in ordine inverso riproduce l’albero di partenza.

Con una copia pulita del riferimento `5344b791` indicata da `BASE`, eseguire dalla radice sperimentale come utente ordinario con compilatore C e BusyBox. Il test CGI usa il wrapper originale come riferimento.

```sh
python3 -B buildroot/package/revival-lan-observer/test-telemetry-cgi.py "$BASE"
python3 -B buildroot/thermal-autonomy/test-adaptive-fan.py
for t in test-fan-sensors test-fan-standby; do
    python3 -B "buildroot/thermal-autonomy/$t.py" \
      --reference "$BASE/buildroot/thermal-autonomy/stable/fan-sensors.sh" --shell busybox sh
done
```

Per la replica ARM del wrapper, aggiungere al primo comando i percorsi di `qemu-arm` e della sysroot BusyBox di prova. Per Samba seguire la [costruzione S1](samba-s1.md#costruzione-e-selezione) con la root S0 r5. Le prove di guasto usano dati sintetici e non inviano comandi al PIC.

[Manifesto e fonti](evidence/sys-01-finalists/v1/manifest.json) · [Impronte](evidence/sys-01-finalists/v1/SHA256SUMS.txt)
