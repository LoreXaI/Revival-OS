# SIM-07C · Contrasti fissati prima della nuova esecuzione

Mandato del 28 dicembre 2026, versione (1) SHA-256 c3e1f0a3f67b60c654d53a493afffa2b3a12157df1d433950aab0f299584ed0a. Responsabile C, B a riposo. Metodo 1.1 main 6e61704, simulatore c18f8df. Il collegamento 100 Mbit/s di QK-TCP ha già distinto ACK trattenuto e scarto della coda. La domanda nuova è quale copia chiuda il vuoto interno con verità nota al ponte, e se il semplice accavallamento basti a produrlo. Nessuna riserva fisica o qualificazione impegnata.

## G · ARM926

Due guest isolati 6.12.119 su socketpair, una coppia di avvii. Due versi, stesso ordine, una connessione nuova per condizione, 12 rilasci di 64 KiB a 4 MiB/s con pausa aggiuntiva di 100 ms dopo il quarto. Riferimento iniziale e finale. Per ogni verso ci aspettiamo quanto segue.

1. Riferimenti, uscita separata e fase separata senza buchi imposti. Conservare anche repliche spontanee.
2. Scarto forzato di un segmento interno della quarta scrittura. Il primo riempimento deve essere una copia. Sorpasso breve di un segmento, primo riempimento originale. Ritardo lungo di 30 ms, prevediamo recupero prima del ritorno dell'originale e duplicato. Un recupero assente o un ordine inverso smentiscono la previsione.
3. ACK cumulativo trattenuto per 60 ms, nessun buco dati imposto. Eventuali repliche favorite sulla coda da 376 B. Non è richiesta la loro comparsa in ogni esecuzione.
4. Uscita a 100 Mbit/s e secondo ingresso sintetico di 16 trame massime, una per tempo trama, priorità al concorrente nei pareggi, FIFO da 8 trame massime inclusa quella in servizio. Il contendente occupa solo tempo di servizio, senza payload aggiuntivo al guest. Prima del quarto blocco la coda è normalmente vuota. In sovrapposizione sono attesi scarti e almeno un buco nella sequenza. La separazione di uscita o di fase di 5 ms deve evitarli. Un fallimento del controllo va segnalato. La schedulazione host può interrompere una raffica. I confronti sono di meccanismo, senza taratura.
5. Previsione esplorativa, TSval di riempimento strettamente maggiore suggerisce una nuova emissione. Contare falsi positivi, falsi negativi, parità e copertura. Nessun vincolo sul valore +3. Richiedere integrità, corrispondenza dei byte ripetuti e svuotamento del ponte. Scarti RX guest o timeout impediscono attribuzione pulita. Nessun cambio soglia a posteriori.

## S · Switch sintetico e residuo

A 1 Gbit/s con ingresso non più veloce dell'uscita e un solo mittente prevediamo assenza di accumulo oltre la singola trama. Due ingressi sincronizzati possono saturare una FIFO finita. Stessa dose sfalsata o diretta altrove deve separare congestione e traffico estraneo. Con pressione RX, PAUSE efficace con margine per i dati già in volo deve poter ridurre gli scarti aumentando la latenza, e può spostare gli scarti a monte. Una porta distinta deve restare libera se non condivide il tratto sospeso. Variare capacità e fasi indipendentemente da 9/9/12. Scenari sintetici, nessuna dimensione implicita del Netgear.

Ricostruire R per origine, blocco e dose. R alto senza perdita e perdita con R basso falsificano sufficienza e necessità nel modello. Controllare ingressi a pari offerta, ritardo del solo lettore, scarto locale dopo NIC, finestre sfalsate. Gli indicatori a consuntivo non sono allarmi. Valutare recupero e lavoro concorrente separatamente. Per gli altri contrasti vedere le previsioni specifiche delle sezioni RX, geometria e contesa.
