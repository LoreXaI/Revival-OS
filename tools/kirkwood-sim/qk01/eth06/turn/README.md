# ETH-T0 v4 e SATA-01B

Prove offline senza collegamento al dispositivo. Usare un albero del laboratorio separato. Non sovrascrivere gli ingressi. I risultati pubblici si trovano in `wiki/docs/testing/evidence/eth06/t0-sata01b-v1`.

## Stesse banche prima e dopo lo stop

Preparare le variabili assolute TREE, HISTORIC e H3 come nella [fixture ETH-T0](../t0/README.md). Dalla cartella di questo file eseguire `python3 -B check_toggle.py`. Il programma applica i controlli aggiuntivi alla sola copia temporanea dell'harness. Verifica prima le impronte originali e dopo il test l'impronta della nuova sequenza di pagine. Il riarmo supplementare cambia il clock sintetico dei casi successivi. La fixture storica e il driver restano immutati.

## Coppie archiviate e nuova ricostruzione

`audit.py` accetta nell'ordine la distinta kernel H3 completa, la cartella contenente la patch SATA-01B del ramo experimental/sata-mv a e6555469, la coppia H3-01B, la radice della fixture t0, i sorgenti isolati H3.c e T0.c e l'immagine p1 e08 come file regolare. Richiede debugfs in lettura. L'uscita coincide con inputs.json e conserva la stima preliminare per il quarto profilo.

La [ricostruzione in memoria](combo/README.md) verifica poi quella stima, i parametri e la distinta di ritorno. Il risultato finale corrisponde a combined.json. Servono archivi privati e toolchain originali. I controlli host non sostituiscono le verifiche di avvio, riserve, moduli, binding o recupero sul TS-419P+.
