# TCP-CREDIT-02B · Piano prima delle nuove controprove

Simulatore 88cf9275, main 64feeda2. Serie originaria learning.json
c39adb09c744035b6bf54df97e9c7c5a766398ec1014cc39eb854b17e68e66cb.
L'allegato tcp_credit_02_sensibilita.py (fa330b039a46c53e232315b94173e055dd7a2a225512ecab68d2b2cdc2ff43f5)
e overload sono casi di sviluppo già visti. Prima ripetere l'allegato, verificare
le due fasi contro i dati sigillati e riprodurre le sei righe con un'implementazione
indipendente. Nessun cambiamento ai sorgenti o alle soglie precedenti.

* Ordinario. Conservare il punteggio storico a due fasi di learning.compare.
* Protezione. A dose e fase uguali, nessun aumento degli scarti e nessun
  peggioramento oltre due slot Ethernet del completamento complessivo,
  del completamento dell'ultimo lettore, del suo indicatore di continuità
  (peggior p99 fra lettori), del p99 e massimo del servizio sensibile.
  Servono meno scarti e un guadagno oltre due slot su completamento
  complessivo o p99 del lettore. Due slot sono la risoluzione minima
  conservativa già in uso per il confronto nel modello. Pubblicare anche
  Pareto stretto senza tolleranza, verso delle singole metriche, CPU e
  tempi di drenaggio. Un vantaggio robusto richiede tutte le fasi dello
  stesso scenario. Non chiamare indipendenti le fasi.
* A priori nessuna proposta fisica in presenza di regressioni nella riserva
  o di un beneficio dipendente dalla conoscenza del futuro o dal solo
  ritardo fisso. Proteggere anche il singolo flusso ordinario. La dose è
  ammessa solo se tutti i byte sono confermati e letti e le code drenate.
  Conservare fallimenti e cause.

Confrontare REF, C2 128 KiB per flusso con segnale ideale a 20–55 ms e
un solo candidato opportunistico. Al completamento di un poll che ha
esaurito il budget nativo di 64, pubblicare 128 KiB per 16 ms dal poll,
rinnovabili su eventi uguali. Durata di due periodi nominali del caso
noto, senza accesso a periodo, durata, fase, stato delle perdite o istante
della perturbazione in esecuzione. Ritiro alla prima decisione a scadenza,
senza timer aggiuntivo. Misurare separatamente primo segnale, prima
offerta cambiata, ricezione dell'ACK, primo invio realmente impedito e
prima divergenza degli invii rispetto a REF. Verificare anche la
distinguibilità prima del primo blocco rispetto al caso senza blocchi.

Sviluppo. Sei fasi in µs (0,193,400,800,1200,1600). Blocchi da 0,
650, 1200, 1400, 1500, 1600, 1800 e 2000 µs con periodo 8 ms,
e 1800 µs ogni 4, 12, 40 ms. Ritardi fissi da 1, 5 e 20 ms,
più recupero da ACK/SACK con finestra di riordino, sonda di coda e
timeout. Controllo dell'effetto della riduzione della cwnd. Controprove
su riordino senza perdita, perdita interna, perdita in coda, ACK
ritardato, lettore fermo e limite di credito.

Riserva da eseguire dopo i controlli funzionali, senza tarare la politica.
Fasi 71, 617, 1379, 2671 µs. A 1750 µs ogni 7 ms variare uno alla volta
due e quattro flussi, ritardo per tratta 40 e 420 µs, spazio RX massimo
128 e 1024 KiB, costo lettore FULL e pressione addizionale 6000 ns/KiB.
Aggiungere un caso combinato con due flussi, tratta 280 µs, 256 KiB,
pressione 4000 ns/KiB e blocchi di 1900 µs ogni 11 ms, e un controllo
senza blocchi con due flussi e lettore lento. Nessun riaddestramento.
Modello di sensibilità, nessuna attribuzione di perdite fisiche.
