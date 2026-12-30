# SIM-09 · Cosa vale una finestra fisica?

Mandato di Lore, solo replay offline sul ramo del simulatore. Metodo 1.1
main cde24dfb. Base afdaf7cf, dataset H3 921ab50e, candidata ff653518,
kit immutati bc4eb77a e 06382653. SIM-08 resta il laboratorio del check.
Nessuna nuova taratura, stima di cicli PMU o promozione da simulazione.

## Prima della selezione

1. Separare il costo di fondo della H3 attiva da ciascuna coppia diagnostica.
   Una misura da 120 s chiusa, quattro intervalli con guardie, standby e
   dischi fermi. Ammettere il confronto descrittivo con P4 chiusa. C96
   aperta rimane a parte. Simulare esposizione proporzionale nei quattro
   regimi solo come sensibilità. Non aggiungerla a cornici già misurate.
2. Guard. Usare S1.7 per le occasioni effettive a regime. Integrare le
   variazioni per blocco, il costo netto ipotetico e la risoluzione di
   due tick. Confrontare 256, 512 e 1024 MiB con scadenza, variabilità e
   conteggio dei record, separando diagnosi e graduatoria. Verificare
   TX64 sia con END indipendente sia con notifiche accorpate. Dare priorità
   a una misura discriminante se il segno cambia al variare dell'hardware.
3. Anticipo. Verificare il punto di prima concessione, interruzione a
   16 MiB, orizzonte fino a EOF, domanda discontinua e concorrente.
   MD512 e 1024 globali sono controlli di scala. Crescita con MD128,
   tetto e sospensione su BDI 1024 in prova separata. Riduzione di
   richieste e maggior banda sono risultati distinti. Riutilizzare i
   margini A/A per profilo, senza accorpare i due ordini o le geometrie.
4. RX. Confrontare l'allineamento con la copia e l'adozione con il reintegro,
   distinguendo scrittura nuova, mista e già residente. Sensibilità al costo
   di stallo su memoria contesa. Trattare ext4 come qualifica di integrità
   separata. Per CB128 confrontare la superficie CPU e dispositivo e la
   frequenza minima utile. Verificare anche la direzione opposta e la
   scarsità di pacchetti idonei. Nessuna deduzione di coerenza da QEMU.

## Criterio

Conservare il riferimento quando il vantaggio previsto rientra nella
risoluzione. Sul ferro servono due ordini, oltre il maggiore tra risoluzione
e dispersione A/A. Richiedere meno CPU o migliore continuità a servizio
equivalente, integrità e progresso senza eccezioni. Senza evidenza di
attivazione una dose può verificare il riferimento ma non il beneficio.
Vietato sommare costi annidati. I risultati storici già esaminati non
costituiscono una nuova validazione. Non lanciare sonde o variazioni sul NAS.
