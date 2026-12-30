# DIAG v3 · prima scheda per A e B

**Immagine TX sola.** Usare esclusivamente il derivato V3-TX di A
`diag-v3/a/tx/diag.json` con SHA-256
`377a61ca5cb926fc5e712fa9f07065fe8caa5df3d1050d1aefd8b98e2cd54271`.
Forward `15d95cdd`, immagine `952d7e42`, note `7fdcfd28`, ritorno `ec53dde3`.
Il kit storico `bdd81c71` conserva la vecchia etichetta v2 ed è soltanto
l’ingresso della replica. Il payload è invariato. La variante RA `fe802db1`
rimane separata e fuori da questa procedura. B mantiene l'esclusiva. Nessun programma di scrittura
NOR in questo kit. Usare il contratto di custodia, identificazione, recupero
e riavvio di A e B già qualificato per DIAG v2. Non sostituire moduli.
Richiedere verifica indipendente di A su immagine, DTB, margini, base di
partenza v2, ripristino H3, p1 N256 e servizi prima della transizione.
La simulazione del prefisso del packager usa FF. Verificare anche la
convenzione 00 del writer nel controllo autonomo di A. Non scambiare i digest.

## Come distinguere le modalità?

All'avvio `cat /proc/revival_v3` deve mostrare `v3 tx=0 mask=0 owner=0`.
Lettura unica di almeno 56 byte in stato stabile, privilegi CAP_SYS_ADMIN.
È uno snapshot RAM globale sulle due porte. Il campo owner segnala l'esclusiva
anche quando il profilo è già spento. Nessuna lettura aggiuntiva del MAC.
La chiusura del controllo non identifica il kernel di ritorno.

Riutilizzare il processo proprietario `collect` di kit2. Gli esempi sono
gli argomenti del figlio del custode di B. Avviare con stdin controllato,
stdout binario separato da stderr, senza pipe che impediscano il drenaggio.
Non usare da shell interattiva. Le due modalità nuove usano gli stessi
record a 64 byte ABI2 con codici di profilo estesi. Il riduttore v2 resta
invariato per le modalità precedenti.

| Profilo | Argomenti per collect | Stato pronto |
|---|---|---|
| REF appaiato | `0 8 1 30000` | `v3 tx=8 mask=0 owner=1` |
| guard | `0 4 1 30000` | `v3 tx=4 mask=0 owner=1` |
| OBS REF | `451 8 65535 5000` | `v3 tx=8 mask=451 owner=1` |
| OBS guard | `451 4 65535 5000` | `v3 tx=4 mask=451 owner=1` |

1. Richiedere porte e produttori drenati, nessuna sessione aperta, identità,
   clock e condizioni in PLAN.md. Conservare RX250/TX0, RX128/TX512.
   Non sovrapporre prove sulle due porte, RA, RR o altri esperimenti.
   Le modalità 0/1/2 di v2 restano disponibili per regressione, fuori dalla
   graduatoria. Non attivare HR 2 ms. S7.10/11 esclusi con 4 e 8.
2. Attendere READY e leggere lo stato prima di ammettere il carico. Nessuna
   interrogazione periodica durante la misura. Concludere il carico e il
   drenaggio con margine sulla scadenza, ricontrollare lo stato, inviare
   l'unico byte S senza newline, leggere tutto lo stdout e attendere
   STOPPED con zero persi, motivo 1 e uscita 0. Richiedere stato iniziale
   ripristinato. La registrazione a maschera zero deve dare esattamente
   64 B e zero eventi. Il controllo a tempo è un lavoro differito,
   con possibile ritardo sul tick. Scadenza superata invalida comunque il
   confronto anche se il profilo appare ancora attivo. Scartare lotti
   con margine finale minore di 100 ms o bordi incompleti.
3. Per errore, EOF, morte del proprietario, esaurimento buffer o scadenza,
   chiudere il figlio secondo il custode, attendere il rilascio, rileggere
   stato, controllare code e servizi. Non accettare risultati o riarmare
   con stato dubbio. Un duplicato ereditato del descrittore può ritardare
   il rilascio. Nessuna dipendenza da RX o TX successivi per il ritiro.
4. Per il ritorno ordinario usare la coppia return verificata da A e B,
   verificare note H3 `ae6beb31`, root e p1, md e servizi, assenza del
   controllo v3. In caso di mancato avvio applicare solo il rientro
   presidiato di A e B. Nessun ripristino fisico eseguito da C.

## Quali dosi e controlli?

Prima ultimo invio isolato, pause, ripartenza, brevi raffiche, RX COPY
e SPLICE, TX con TSO, bidi. Usare la stessa fixture di HR, contenuto
distinto per offset e verificato fuori dal tratto utile. Dosi brevi
compatibili con la scadenza. Riferimenti a entrambi i lati, ordini AB e BA
e soglie del piano. T1 64 µs è rinviata e fuori dal lotto guard. Richiedere RX invariato e ritorno
confermato secondo [TX-RECLAIM](../txreclaim01/BANK.md). Non confondere
la durata del processo con il tempo di servizio. Rilevare preambolo,
tempo utile e drenaggio separatamente. Conservare la provenienza di ogni
contatore. Non tentare di riprodurre guasti sulla porta di gestione.

Solo diagnosi breve fuori graduatoria. 451 comprende S1, S2, S7, S8 e S9.
Su S1.7 command=0xffffffff indica una lettura omessa, mai una coda attiva.
Il timer Orion usato dalle sonde è MMIO e può alterare la discriminante.
Nessuna lettura di controllo sostitutiva nel percorso dopo la writel.
Su riferimento e guard controllare nuovi eventi dopo ACK, eventi ripetuti
o mancanti, repoll, errori, riattivazioni, ultimo SKB e coda arrestata.
Dove le sonde non bastano a provare una relazione lasciare aperto il dato.
Il ritorno completo a H3 resta obbligatorio per chiudere la qualifica.

## Cosa ha verificato la revisione finale?

* Dopo aver separato EXT (bit 1), la sola causa estesa conserva il percorso
  v2. Con qualsiasi END resta la lettura del comando. Con causa principale
  senza END il ramo guard usa U32_MAX, che non può creare lavoro END.
  I completamenti estesi e il lavoro RX mantengono le rispettive maschere.
* Né 4 né 8 impostano PHY_HR. Il kernel respinge PHY_DECIDE in entrambi.
  La diagnosi con 451 è separata. Il guest ha registrato 454 eventi S7
  ed S8 con guard e nessun S1.7 del Marvell. La verifica della sentinella
  sugli eventi di porta è quindi sintetica.
* receipt.py valida il formato, il motivo di chiusura e la scadenza,
  riportando margin_ns. Il custode deve imporre anche margin_ns >= 100000000,
  evidenza dei bordi e drenaggio. Il riempimento del buffer incrementa
  lost al primo evento in eccesso e non disarma da solo il profilo.
* Resta decisivo l'ordine tra ACK del registro delle cause e nuova
  asserzione. Un'eventuale lettura che drenava scritture pendenti potrebbe
  contare anche con zero bit END. Nessuna stima di IRQ risparmiati.
  Il riferimento appaiato 8 ha il nuovo ramo di controllo. La differenza
  rispetto alla v2 va misurata a parte.
