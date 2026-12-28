# MEM-04C · Controllo autonomo con due regioni identiche

Dopo il controllo ABBA, prima del banco separato. Stesso binario ARM in QEMU user e sistema, riferimento nativo host separato. Due ordini e almeno due misure per condizione. Registrare tempo CPU e trascorso per ogni tratto, censire inversioni. Integrità obbligatoria. Escludere la prima iterazione dal confronto a regime, mantenendola pubblicata.

Se conta una collisione di traduzioni del guest ci aspettiamo che almeno a un multiplo di 256 pagine la mediana CPU per MiB superi di due volte quella a +1 pagina in sistema con letture di 128 KiB. Prevediamo un rapporto inferiore a due in user e su host per la stessa coppia. Distanza in pagine, offset entro la pagina e taglia del blocco sono fattori distinti. Un costo legato al solo confronto di libc dovrebbe sparire con un confronto indipendente a parole. Variare la sequenza delle pagine a pari dose. Controllare anche una sola coppia di pagine ripetuta. Nessun trasferimento dei tempi al NAS.

Controllo di stato negativo con differenza in testa e in coda, fuori dai cronometri. Nessun campionamento dei dischi o dei servizi. Il comando autonomo per l'eventuale banco deve essere ricompilato senza il supporto di PID 1.
