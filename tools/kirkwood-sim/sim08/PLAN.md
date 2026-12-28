# SIM-08 · previsioni prima dei nuovi GET

Base 6c2b431. Piani paralleli SERVICES e MODEL congelati per digest
add2f8724d71936cfca9566849358e244760ea11845c1e8b1c5b82b94a972052 e
ba73891286d2065017463df412f1be67b05ad2726f21e62756d522d18120107f.
Riuso B04/B05, stesso GET 49 MiB cifrato da tmpfs. Nuove finestre,
non campioni di calibrazione. R4 ARM926, RAID1 512 MiB per membro,
check 32 MiB/s con anticipo 1 o 5 s e sfasamento di 500 ms. Controlli
idle, 24 MiB/s (checkpoint di 32 MiB fuori fase), READ 2 MiB.
Riserva per il costo di richiesta a parità di volume, READ 960 KiB
fuori campione contro 1 e 2 MiB. Stesso buffer client quanto possibile.

Se domina il controllo MD a 32, attendiamo almeno quattro pause >150 ms
con distanza fra picchi vicina a un secondo (mediana 0,85–1,15 s)
in almeno due GET nativi da 1 MiB. Ripetere a 200 ms come sensibilità.
La cadenza in secondi dovrebbe sopravvivere al cambio di taglia mentre
cambia il passo ordinale. Prevediamo più interferenza nelle richieste
esposte alla produzione MD che nelle richieste durante msleep. Verificare
l'ordine degli eventi anche con gli estremi di sincronizzazione. Se la
firma persiste senza check, esaminare le cause comuni. Il solo replay
dei picchi storici non è una conferma indipendente.

Isolare quantizzazione intera e attesa, confrontando 500 e 100 ms,
e denominatore a tick con attese brevi. Una sola riduzione del sonno
può lasciare intatte le onde a 1 Hz. Ci aspettiamo picchi inferiori
con entrambe le modifiche, più risvegli e costo CPU da controllare.
Conferma esplorativa se il massimo scende di almeno il 15% in entrambi
gli ordini a 1 MiB contro nativo strumentato, banda GET e velocità
MD a dose intera entro -5%. Nessuna promozione da questo test. Separare
durata della finestra, completamento check, CPU totale e residui.
Escludere errori integrità, RAID degradato, mismatch, limite diverso,
GET a cavallo di fine check, overflow, trigger monchi, mancato rientro.
Mantenere gli scarti e separare controlli senza sonde e con sonde.

## Sensibilità predefinita dopo il primo ordine

Il risultato iniziale suggerisce un residuo alle scale brevi. Prova
distinta a 5,25 e 5,75 s, due coppie, ordine invertito. Con denominatore
a tick e pausa di 20 ms si attende un picco di completamenti in 100 ms
inferiore al nativo e più risvegli. Richiedere gli stessi criteri del
primo confronto per la continuità. Verificare annullamento, ripartenza e
ripristino soltanto su array virtuali usa e getta. Non contare questa
serie come conferma delle soglie a 100 ms. Variazioni host non controllate.
