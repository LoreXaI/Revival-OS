# SUPERVISE-NATIVE · Verifica periodica senza riconfigurazione

Il prototipo è separato dalla root in servizio. È specifico per la p1 N256
della 1.91. Il ramo sano usa funzioni collegate nello stesso processo. Il
ripiego usa una sola esecuzione del controllo originale. Non si installano
nuovi servizi. Il riferimento operativo resta la shell e il controllo
comparativo è la [shell alleggerita](../supervision/README.md).

## Qual è il contratto?

Si applicano il [piano](../PLAN.md) e i [criteri sui cicli](../SUPERVISION.md).
La CLI della shell e l'inizializzazione della directory in S58 vanno
conservate anche in una eventuale integrazione. Il binario di laboratorio
richiede la directory già inizializzata, una radice nota e la medesima
composizione dei servizi. Il solo comando run può essere sostituito.
La CLI observe prende il lock di controllo già esistente solo se libero,
senza creare o troncare file, e non esegue ripristini. In questo profilo
i lock sono aperti anche in scrittura, senza scrivere. Per osservare
mentre il riferimento è operativo serve provare il sonno naturale e il
margine per concludere prima del giro successivo.

1. Il worker detiene worker.lock. Senza occupare check.lock prepara un
   campione di stato, array, avvio, protezioni e intenzioni. Mantiene
   l'identità di /run/interface fino alla decisione. Nessun lock di
   servizio può essere detenuto in questa fase.
2. Acquisisce check.lock senza attendere. Un lock conteso fa saltare
   quel controllo come nella shell. Rivalida lo stato. Un arresto
   intervenuto nel frattempo impedisce il recupero. Il percorso quiesce
   originale resta titolare della pubblicazione dello shutdown.
3. Le funzioni per [SMB e NFS](fileservices.md), [rTorrent e
   Observer](managed.md) e [Discovery](discovery.md) acquisiscono e
   rilasciano un lock locale per volta. Le prove a ciascun passaggio
   sono puntuali. Non si conserva un verdetto fra due giri. La sola
   identità di un file o di un processo non certifica un listener.
   Il controllo di servizio in esecuzione si ferma al primo esito
   negativo. L'osservazione completa conserva anche gli altri esiti.
4. Si rivalidano intenzioni, array, snapshot, ticket, condizioni di
   avvio, rete e arresto. Un cambio o una prova mancante invalidano
   l'intera scorciatoia. Il ripiego eredita la stessa descrizione
   aperta del lock 9 e ne controlla l'inode. I gestori originali
   conservano azioni, timeout, contabilità dei tentativi e pubblicazioni.
   Il ripiego non riceve risultati parziali riutilizzabili.
5. Il timer di prova ITIMER_REAL si arma solo durante il controllo rapido
   in run. Il limite di un secondo e la verifica monotona impediscono
   di accettare risultati in ritardo. Un'attesa interrompibile può
   tornare con EINTR. I mutex kernel di NFSD e RTNL possono attendere
   anche oltre il limite. Nessuna garanzia di uscita in un secondo.
   Un timer non disponibile impone il percorso ordinario. La prova
   observe ha invece un limite esterno. Il figlio BusyBox sleep 15
   consente di certificare la scadenza con pidfd durante il prestito.
   Questo è l'unico figlio previsto nel giro sano di laboratorio.

Il criterio per il percorso positivo richiede maschera 31, motivo ok,
nessun ripiego e rc 0. I bit in ordine crescente sono SMB, NFS, rTorrent,
Observer e Discovery. Il motivo service con maschera parziale in run
identifica il primo servizio incerto. Le altre ragioni restano separate.
Il [bilancio](../fallback.py) considera anche i tentativi con molti figli.
Riportare avvio, frequenze sulla sessione e abbinamenti a S7 separatamente,
con almeno due giri integri per confronto. Un ciclo con un solo figlio
non prova da sé il successo del controllo. La misura di prestazione
richiede anche esito del rientro e assenza di perdite.

## Come si riproduce?

Dalla directory di questa nota, con CC compilatore Linux ARM, QEMU
emulatore qemu-arm e OUT directory nuova esterna al checkout, usare
i replay dei tre moduli e i controlli seguenti. La build ordinaria
del prototipo non include il marker. Solo la build di misura usa FD7
sulla pipe privata non bloccante del custode. Una scrittura per giro
dopo il rilascio del lock. La durata del marker esclude la scrittura,
mentre il tempo corrente S7 la include.

```sh
python3 -B build.py --cc "$CC" --measure "$OUT/sn" >"$OUT/sn.json"
for t in full_test core_test marker_test deadline_test; do
    python3 -B "$t.py"
    python3 -B "$t.py" --cc "$CC" --runner "$QEMU"
done
bash guest/run.sh "$P1" "$OUT/sn" "$OUT/guest"
```

Per il guest esportare CC, QA, DT e K con percorsi assoluti. Occorrono
qemu-system-arm, VersatilePB e zImage ARM926 6.12.119. La configurazione
del guest usata per il controllo dei namespace deriva da quella DIAG
VersatilePB con EXPERT attivo e NAMESPACES disattivo. La root p1 e il
secondo disco sono in sola lettura. Il codice guest.sh è riservato
al guest temporaneo senza rete o array. La prova esercita un controllo
in manutenzione, la serializzazione di S58, l'arresto e la ripresa.
Il rapporto conserva i digest di questa esecuzione. La riproduzione
può differire nei tempi, nella confezione ext4 e nel percorso del
lanciatore. Confrontare gli esiti e i binari pertinenti.

Il test deadline_test usa due file sintetici, una sostituzione a
contenuto identico e una pipe con lettura realmente bloccante. Copre
una richiesta di arresto che trova la fase preliminare senza lock e
una che deve aspettare il recupero serializzato. Non simula il rilascio
forzato di mutex del kernel.
