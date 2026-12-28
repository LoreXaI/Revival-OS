# Confronto preregistrato sulle scadenze

Estensione del piano 6d23a34 dopo la prima matrice. Si confrontano la
scadenza incrementale per ogni 128 KiB, le due saturazioni upstream,
il recupero ridotto a 20 e 80 ms e un tetto esplicito di finestre
per attivazione. Ipotesi a 96/32 con fermo di 2 s dopo 5 s di lavoro.
I due secondi recuperabili produrranno un picco superiore al gate
in 100 ms. Stringere il ritardo può perdere velocità se la ripresa
slitta. Il limite per attivazione può contenere il volume ma aggiunge
risvegli. Controlli 30/32, 96/8 e ritardo di servizio di due tick.
Una scadenza anticipata di alcuni tick consente di ammortizzare i
risvegli, con rischio di picchi se il tetto manca.
Portare in guest solo un compromesso che limiti la singola ripresa
a 32 finestre o meno, non superi 200 attese e 7 MiB per 100 ms a
96/32 senza perturbazione e rispetti 32 ±5% anche con due tick di
ritardo, senza riprese vuote. Preferire il minor numero di attese.
Se selezionato, confronto esplorativo con scrittore nelle due fasi
del piano principale. Nessuna selezione su throughput del guest.
