# ETH-06 F3.4 · Fixture P4 per dischi attivi

Il caso di copia lunga richiede che gli attributi SMART si rinnovino durante
il GET. Si prepara un albero distinto da quello di standby. In comune restano
controlli di identità, salute, manutenzione, termica, marcatori e gate con
prova della revisione. Cambiano politica dei due membri e risposta positiva.
Il lettore breve e il suo decoder restano invariati.

Per un membro attivo occorrono stato spinning, firmware passed, salute good,
età degli attributi fino a 300 s, intestazione diagnostica completa per la
stessa sequenza e lo stesso istante e temperatura intera da 1 a 49 °C. Il
limite superiore prudenziale del laboratorio deriva dall'avviso a 50 °C di
revival-storage-health. La politica termica del firmware resta indipendente.
La temperatura non può cambiare senza cambiare l'istante di misura. La prova
rigetta anche membri estranei e regressioni. Il campo positivo `spinning=`
riporta orologio, pubblicazione e limite di età in secondi, poi sequenza e
istante SMART per ogni ruolo. Il valore 300 non è il timer di standby.

## Replica su dati sintetici

Da questa directory impostare percorsi assoluti come nella
[preparazione del lettore P4](../standby_p4/README.md). Usare WORK nuovo.
La procedura seguente compila soltanto il profilo fixture. Per la ripetizione
su ARM usare una seconda destinazione per l'ELF, il compilatore incrociato e
le librerie corrispondenti. L'interprete del test precede il binario.

```sh
python3 -B prepare.py "$LEGACY" "$P4" "$WORK"
CPPFLAGS="${CPPFLAGS:-} -DSTORAGE_BARRIER" sh "$WORK/source/protocol/build.sh" fixture "$WORK/fixture"
python3 -B "$WORK/check.py" "$WORK" "$WORK/fixture"
python3 -B "$WORK/check_overlap.py" "$WORK/source" "$WORK/fixture"
python3 -B check.py "$WORK" "$WORK/fixture"
python3 -B "$WORK/source/health/check_irq.py" "$WORK/fixture"
```

Per le quattro prove su ARM anteporre `qemu-arm -cpu arm926 -L "$SYSROOT"`
all'ultimo argomento. Il clock nei file è sintetico. La sequenza di 136
risposte copre da 0 a 540 s a passi di 4 s. Gli aggiornamenti della fixture
avvengono ogni otto campioni e all'ultimo, con rinnovo se l'età raggiunge
almeno 210 s. La prova non attende nove minuti e non riproduce il produttore
SMART. La sovrapposizione delle pubblicazioni è provata separatamente con
barriere. Il decoder originale invocato dalla prova di sovrapposizione
descrive soltanto i rifiuti.

Prima dell'uso su hardware mancano l’integrazione con il supervisore completo, il
controllo dei due ruoli reali, la copertura temporale end-to-end con le lease,
l'osservazione della pubblicazione spontanea e l'ammissione del file sul
volume. Il profilo di laboratorio non autorizza il banco.

## Confronto con il decoder storico

Ripetere il comando di check.py sostituendo `check.py` con
`check_decoder.py "$FRESH_HEALTH"`. Serve l'archivio privato di B con
`fresh_health.py` e i relativi ingressi verificati per digest. Il test
esercita gli stessi frame e tredici anomalie aggiuntive. Il profilo attivo
rifiuta il formato standby. I due diskseq in ordine provengono dalla fixture.
Nel banco dovranno provenire dal controllo iniziale. Il parser verifica di
nuovo l'età a fine lettura, conserva gli istanti e passa le età al decoder
storico solo dopo il successo del C. Una risposta SD1 negativa conserva
il proprio motivo. La prova riguarda il decoder, senza trasporto remoto,
orchestrazione del carico o qualifica delle lease.
