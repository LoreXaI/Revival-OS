# DIAG-V3-RX · profili indipendenti

Metodo 1.1 main cde24dfb, candidata 1fb35a12, simulatore 258e5d84, H3
e6413c73, N256. Esperimento C isolato. B esclusivo sul banco. A rivede
immagini e ammissioni. La 1.90, i due kit TX e BBL restano separati.

Prima dei confronti si congela REF / 20 / 23 / 23 / 20 / REF, con due
worker e fsync incluso, verifica fuori misura su entrambi i lati. Rifiutare
errori, perdita di riferimenti, contenuto divergente, controlli estranei,
assenza di ingresso nel ramo studiato. Su file nuovo verificare la quota
di pagine adottate, su riscrittura richiedere zero adozioni a cache piena.
Confrontare CPU per MiB e continuità del secondo servizio sul silicio.
Beneficio richiesto in entrambi gli ordini superiore alla dispersione A/A,
nessuna regressione oltre tale dispersione su riscrittura, latenza p99
e banda utile. Ripetere A/A se la risoluzione dei tick o la deriva
impediscono il confronto. Nessuna stima di CPU NAS dai tempi QEMU.

Separare ext4 perché interessa il boot. Per RX-SYNC non pubblicare mai
uno SKB con coda a proprietà incerta. Riapertura solo con prova sul ciclo
completo. Nessun cambio a coalescenza, crediti H3, MD128 o selettore RAID.
