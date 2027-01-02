# READ-04B · Quanto costa conservare le garanzie di Relative512?

**Conserverei il selettore di H3.** A domanda e stato iniziale uguali,
[small.patch](small.patch) recupera 32 B dei 558 B aggiunti da Relative512
e lascia due siti di diramazione condizionale ARM in più. Il passaggio
dal gruppo a un'altra copia può ancora scegliere un membro occupato.
La variante resta una controprova offline su Linux 6.12.119. Nessun
modulo caricato, modifica alla candidata o variazione a GROW512.

## Perché conservare i passaggi del selettore

* [La soglia io_opt](https://github.com/torvalds/linux/commit/12cee5a8a29e7263e39953f1d941f723c617ca5f)
  nasce per SSD. Richiede la storia della sequenza sul membro e una visita
  alle copie successive. Gli HDD sono esplicitamente esclusi. La soglia
  del dispositivo da sola non rappresenta il costo di un riposizionamento.
* [La correzione della preferenza per una copia libera](https://github.com/torvalds/linux/commit/257ac239ffcfd097a9a0732bf5095fb00164f334)
  dopo [FailFast](https://github.com/torvalds/linux/commit/2e52d449bcec)
  mostra come cambiare la lunghezza della visita possa variare sia il
  servizio sia il trattamento degli errori. La coppia di controlli sulle
  copie e il bit per BIO hanno significati distinti.
* [La separazione fra sequenzialità e distanza](https://github.com/torvalds/linux/commit/0091c5a269eca7ab0e057c3083804daed9997f08),
  [l'eliminazione del ricontrollo Faulty sotto RCU e pending](https://github.com/torvalds/linux/commit/414e6b9a7032a6c2f5ddf018fdb199190b075170)
  e [la scomposizione di read_balance](https://lkml.rescloud.iu.edu/hypermail/linux/kernel/2402.3/05503.html)
  consentono di riusare i percorsi esistenti di selezione e ripiego.
  [READ_ONCE e WRITE_ONCE per le stime di sequenzialità](https://github.com/torvalds/linux/commit/e12e619c2e2d0c3f42b14e9ef1ab778e696ffffd)
  sono un precedente di cautela. Due letture separate non stabiliscono
  un'istantanea coerente, né la provenienza delle richieste.
* Su [RAID10](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid10.c#L790-L834)
  la distanza può diventare zero se una copia near è libera. Il commento
  esclude la scorciatoia per far per la regressione sequenziale. Resta
  distinta [la politica per SSD](https://github.com/torvalds/linux/commit/e9eeba28a1e01a55b49cdcf9c7a346d2aaa0aa7d).
  La disposizione delle copie e i candidati sono specifici del layout.
* [RFC e obiezione sulle fusioni dei piccoli BIO](../PRECEDENTS.md)
  motivano il mantenimento della condizione di BIO intero da 512 KiB.
  Nessuna nuova dipendenza o importazione da altri implementatori.

## Una sola modifica sperimentale

La patch si applica direttamente al RAID1 di H3. Conserva
`should_choose_next` e separa il caso rotazionale, con rientro immediato
su coda vuota, retry o dimensione diversa da 1.024 settori. Se questi
controlli scartano l'opportunità, manca anche la lettura del parametro
nel nuovo ramo. Un HDD occupato su una BIO intera passa alla verifica
del gruppo relativo. Con parametro a zero si esce prima di controllare
gli altri slot. Una sola lettura dei flag per membro nel controllo
aggiuntivo verifica In_sync e l'assenza di FailFast e Nonrot. Se il
contatore globale dei non rotazionali fosse ancora zero ma il secondo
membro risultasse già Nonrot, si rimane prudentemente sul nativo. Il
confronto di parità riguarda configurazioni coerenti.

`ctl.readable_disks` compare solo nel test postincrementale contro 1.
Al passaggio oltre il ritorno HDD originale si imposta 2, oltre la
soglia. Il bit già armato resta tale, altrimenti una visita aggiuntiva
non può armarlo. Questo elimina una variabile e lega la patch alla
semantica attuale di quel campo. **Non rappresenta più in quel punto
il conteggio reale**. Se il campo avesse altri consumatori andrebbe
conservato il booleano esplicito. È un ulteriore motivo per lasciare
questa soluzione in laboratorio. Restano le esclusioni per md diverso
da md0, numero di dischi, ricostruzione, degradazione, sostituzioni,
BBL e copie non idonee. Nessuna seconda scansione, nuova allocazione,
divisione, attività pianificata o stato per lettore.

## Risultati statici e differenziale

| Variante | GNU text Δ B | Sezione .text Δ B | Righe +/− | Decisioni Δ | Branch condizionali ARM Δ |
|---|---:|---:|---:|---:|---:|
| H3 originale | 0 | 0 | 0/0 | 0 | 0 |
| HDD-next | 258 | 132 | 17/3 | 11 | 9 |
| Keep | 458 | 332 | 39/11 | 21 | 18 |
| Relative | 530 | 404 | 43/11 | 23 | 20 |
| Relative512 | 558 | 432 | 44/11 | 24 | 20 |
| Small | 526 | 400 | 41/6 | 22 | 22 |
| RR-LBA | 664 | 516 | 51/4 | 29 | 27 |

Confronto degli oggetti completi. Riferimento GNU text 27.014 B,
sezione eseguibile .text 25.868 B, 536 siti di salto condizionale.
Le varianti aggiungono 4 B BSS e 0 B data. Su Small la sezione
.modinfo cresce di 93 B e __param di 20 B. Due chiamate di divisione
preesistenti per oggetto. Righe del diff senza vuote e commenti, decisioni
come saldo lessicale di `if`, `&&`, `||` e `?`. I salti sono siti statici
di `b<cond>` su tutto l'oggetto. Queste grandezze non misurano il numero
di istruzioni effettivamente eseguite, i cicli o il costo applicativo.

[Replay](replay.py) esteso dalla [fixture MD](../mdcheck/README.md).
Su 156.672 decisioni, 34 stati × 4 maschere sequenziali × 4 maschere
di occupazione × 4 flag × 9 soglie × 8 lunghezze, Small e Relative512
coincidono su tutti i campi. Rispetto al nativo cambiano 108 destinazioni
e nessuna lunghezza, indicazione FailFast o decisione di retry su errore
simulato. Separatamente, su 5.824 bordi con una sola copia sequenziale
si hanno 144 cambi previsti. Sono ingressi singoli su host, senza corse,
completamenti fisici o verifica della persistenza BBL.

I casi di controllo in `examples_native_relative512_small` riportano
in ordine disco, lunghezza in settori, R1BIO_FailFast, MD_FAILFAST,
retry sul completamento fallito. Il nome elenca caso, maschera delle
sequenze, maschera delle code occupate, distanza e lunghezza in settori.
Soglia di 1.024 KiB e REQ_RAHEAD. Due eccezioni interessano il simulatore.

* Se rd0 è occupato e sequenziale, anche rd1 occupato può essere
  eletto quando risulta sequenziale a sua volta. Basta la coincidenza
  della sua head_position. Lo mostrano `ordinary-3-3-2048-1024` e
  `other_head-1-3-2048-1024`. La rivalutazione non equivale a trovare
  una copia libera.
* Una BIO da 256 settori sul confine 2.048 resta su rd0. Una da 1.024
  può cambiare a 2.304. A 3.072 la finestra utile è già superata. Una
  successione di BIO piccole può quindi saltare un intero cambio. Gli
  esempi sono decisioni condizionate sullo stato indicato.

## Riproduzione

Dalla radice di `tools/kirkwood-sim`, con `TREE` pari alla copia
GROW512 `target2` e `OUT` nuova directory esterna a Git, eseguire

```sh
nice -n 19 python3 -B -m read04.small04b.replay "$TREE" "$OUT" > "$OUT.json"
sha256sum "$OUT.json"
```

Digest atteso del JSON
`64b5b88ab61ca30c102abef4d04f8417502bc4d577ea03ac537ab250d4a04cdd`.
Il comando richiede sorgenti e toolchain fissati da
[arm_objects.py](../arm_objects.py), verifica il confronto binario di H3
e scrive solo nello spazio di prova. Il ritorno consiste nell'escludere
la patch. Nessuna esigenza di ripristino sul sistema fisico.
