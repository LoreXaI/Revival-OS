# ETH-06 · coppia TCP del laboratorio

Il mittente del blocco 189 è riprodotto sul Ryzen Linux 7.0.0-56-generic a 1.000 Hz, con un ricevitore ARM926 isolato. Si misura una riproduzione, senza riaprire la validazione del turno 85. I risultati e la verifica indipendente sono nel [dossier](../../../../../wiki/docs/testing/eth06-f6.md). Il kit del NAS resta immutato.

## Cosa si può rigiocare

Dalla directory qk01, nella copia privata del laboratorio in cui LAB_RESULTS è la radice delle campagne, eseguire

```sh
python3 -B -m unittest eth06.peer92.test_peer
Q=$PWD
P="$LAB_RESULTS/eth-06/a/f6-92/peer"
B="$LAB_RESULTS/eth-06/b/f6-peer92-pc"
python3 -B -m eth06.peer92.audit "$B/guest-output-02" "$B/guest-captures-02"
(cd "$LAB_RESULTS" && PYTHONPATH="$Q" python3 -B -m eth06.peer92.history "$P/index.json")
```

`history` usa il primo inventario immutabile. Gli indici dei gruppi corrispondono alle fonti elencate in SOURCES. 3 e 10 sono proiezioni, 8 è un'interruzione, 19 è la finestra esclusa dal piano al mancato bordo. I GET ripetuti sullo stesso socket condividono un solo delta. `audit` contiene le attese del replay del lotto chiuso. Usare `decode` per dati nuovi. Confrontare gli header indipendenti in ciascun verso, senza imporre un ordine tra due code diverse. I timestamp del TAP provengono dal relay prima dell'inoltro, quelli eBPF dai punti del kernel. Nessun campo conserva il contenuto del flusso. Il guest usa in memoria anche i frame sintetici durante la riduzione.

## Come preparare la sonda

Solo PC di laboratorio, con versione, BTF, interfaccia e sottorete verificate. Gli offset valgono per la sola build qualificata. Per una build diversa ricontrollare anche argomenti e ritorni, posizione dei tracepoint, flag e temporizzazioni. L'oggetto e il loader generati sono privati. Compilazione effettuata con Clang 21.1.8 e header libbpf 1.6.3, estratti senza installazione. Da qk01 con CLANG, INCLUDE e directory privata OUT

```sh
python3 -B -m eth06.peer92.btf_offsets
cd eth06/peer92
"$CLANG" -target bpf -O2 -g -Wall -Werror -I"$INCLUDE" -I/usr/include/x86_64-linux-gnu -DTAP -DSENDER -c observer.c -o "$OUT/obs.o"
python3 -B pack.py "$OUT/obs.o" > "$OUT/tap.py"
sha256sum "$OUT/tap.py"
```

Le informazioni di debug possono dipendere dalla directory di compilazione. Il responsabile B controlla il digest del loader e consegna per pipe solo i byte approvati al processo isolato. Interprete di sistema isolato, Python 3 con -I -B. Controllo privato nel registro di B, nessun servizio permanente. Il primo tentativo con BCC si è chiuso con SIGABRT prima del traffico. Solo libbpf ha completato la prova. Il profilo TAP usa netif_receive_skb_entry nel percorso tun_rx_batched. Omettendo TAP si compila la variante igb con napi_gro_receive_entry. SENDER aggiunge i quattro ingressi e uscite fentry/fexit e il riscontro tcp_retransmit_skb. I nomi logici kfunc e kretfunc restano nel protocollo di controllo, sections espone gli agganci reali. Nessun caricamento su igb in questo lotto.

## Come riprodurre le condizioni

Preparare in una nuova directory privata gli ingressi QK-TCP mediante f6_native.prepare e il compilatore storico. Scrivere prepared.json con le chiavi p (percorsi restituiti come stringhe) e pins. In uno spazio di rete temporaneo dedicato ammettere esclusivamente loopback e TAP qk92 di proprietà dell'utente di laboratorio, MTU 1500, PC 192.0.2.1/24 e guest 192.0.2.2, nessuna route esterna. Il controllore verifica lo spazio e il rientro e avvia come utente ordinario da qk01 `python3 -B -m eth06.peer92.guest DISK OUTPUT`. Porte 10001–10012, quattro casi ripetuti per fase. Otto scritture da 64 KiB, drenaggio e prefisso verificato da entrambi, poi suffisso del nono blocco. Il quarto caso di ogni gruppo trattiene il ritorno degli ACK richiesti per almeno 18 ms a partire dal primo, senza duplicare o scartare. Non attribuire al ritardo artificiale un evento già avvenuto prima del primo ACK trattenuto.

Per ogni ARM del guest (solo 10005–10008), passare al loader qk92, IP locale, IP remoto e porta in quest'ordine. Inoltrare READY dopo verifica dei sette agganci, poi STOP su richiesta del guest. La scadenza a 90 s, EOF e i segnali di errore chiudono la finestra. Dopo il distacco verificare STOPPED, causa, tuple, integrità e conteggi. Conservare privatamente PORT.json (ready, stopped) e PORT.bin, quindi confermare STOPPED. Attendere DONE e il rientro del guest. Non aprire flussi reali in questo protocollo. Filtri di namespace e porta oltre alla quaterna derivata dal SYN. Le sonde globali pagano comunque il filtro su altre connessioni.

## Come riutilizzare i dati

`replay.flow` accetta metadati decodificati di una connessione con SYN in entrambi i versi e consegne osservate sullo stesso clock monotono del PC. Ricostruisce intervalli relativi, ripetizioni, ACK, SACK/DSACK, chiusura dei buchi, finestre grezze e stato delle consegne. Per il confronto con F2.5 usare `join_ranges` solo dopo aver verificato direzione, sessione e origine di sequenza comune. Se esiste un proxy usare il socket lato rete. Conservare tutti i candidati in caso di ripetizione. Non sottrarre clock di host diversi. Per il TCP a blocchi usare 65536, per SMB ricavare le frontiere delle READ dal proxy. Una copia locale o un aggregato GSO non provano il numero di frame sul cavo. L'assenza di eventi richiede anche il controllo dei contatori di scarto, del percorso scelto e della copertura.

## Come invertire QK-TCP con 8139cp e virtio-net?

Per il lotto 93 usare la stessa immagine ARM926 VersatilePB 6.12.119 con
8139CP e VIRTIO_NET built-in. A partire dal .config QK RAID1 abilitare
VIRTIO_PCI, VIRTIO_PCI_LEGACY e VIRTIO_NET, quindi olddefconfig e zImage.
Conservare il diffconfig e i digest. La configurazione è comune ai due avvii.
Il campo images.kernel del costruttore storico controlla ancora il prerequisito
QK originale. Per la nuova zImage fanno fede il parametro passato a QEMU, il
piano e la verifica closed.kernel. smb93.py va eseguito dal worktree di
laboratorio con gli ingressi privati di 86. Lo stato del RAID è sintetico.

Ricompilare observer.c senza le opzioni TAP e SENDER, confezionare con pack93.py
e conservare l'output in privato. Il responsabile B crea un namespace nuovo per
ciascun avvio, con solo loopback e una coda TAP effimera qk93 con NAPI, NO_PI,
senza FRAGS, intestazioni vnet o vhost. MTU 1500 e GRO attivo. Passa al processo
guest senza privilegi il descrittore aperto, piano e destinazione nuova.
Il protocollo richiede quattro cicli ARM 445, READY, STOP, STOPPED e termina
con la conferma esatta di check_root seguita da DONE. Il dump QEMU è privato
anche con prefisso a 128 B. Il caricatore libbpf conserva soltanto metadati.
Piano per ogni NIC, GET da RAM di 49 MiB con max read 8 e 1 MiB a QD1,
poi 1 e 8 MiB con finestra predefinita. Il nome del modulo virtio_net e
quello di 8139cp sono verificati da sysfs. Nessuna interfaccia del NAS.

Da qk01, per un replay senza privilegi sul deposito privato di B

```sh
python3 -B -m eth06.peer92.reduce93 "$T/rtl-output-02" "$T/inverse-captures-02" 8139cp
python3 -B -m eth06.peer92.reduce93 "$T/virtio-output-02" "$T/inverse-captures-02" virtio-net
python3 -B -m unittest discover -s eth06/peer92 -t .
```

Verificare prima gli SHA nel deposito e i digest dei due PCAP in delivery.json.
Il replay usa gli intervalli del simulatore, i metadati del socket e la
proiezione delivery92. La cronologia di consegna è relativa al begin del client
sullo stesso CLOCK_MONOTONIC. Le sequenze sono relative a ISN+1 per verso.
Un intervallo tra due sink include tutto il traffico TCP dati del server che vi
cade, anche se riguarda altre READ. I tempi to_ack_ns misurano il primo ACK
cumulativo osservato sul Ryzen dopo i dati. Il dump QEMU serve solo al confronto
degli header e dell'ordine per verso. I contatori di scheda del guest restano
separati dai segmenti TCP sul TAP. Gli scarti RX del guest possono riguardare
il ritorno anche a catture concordi. Nessun fit dei coefficienti fisici.

## Come verificare la ricezione su P4?

Lotto successivo 94, con NAS H3/P4 già in standby e osservatore igb sul PC.
I replay seguenti non si collegano al NAS e non richiedono privilegi.
B è la radice privata eth-06/b, LIVE contiene gli allegati live-92-v1.

```sh
python3 -B -m eth06.f6_smb.extras94 "$B/f6-p4-app-combinations-r2" "$LIVE/physical.json"
python3 -B -m eth06.peer92.receive94 "$B/f6-p4-peer-diagnostic"
python3 -B -m unittest discover -s eth06/peer92 -t .
```

Per rivedere il confronto preservare i tre GET OFF, ON, OFF nella sequenza
originaria. Non integrare la terna nel quintetto o nella serie ABBA. La
sonda usa il medesimo oggetto a due agganci del guest inverso e il loader
di pack.py con eno1. B ha conservato i sei ethtool -k e la firma del socket.
Il censimento della connessione del proxy lega la porta effimera al flusso.

Il riduttore richiede una READ in volo per associare gli intervalli del server
alle risposte cifrate. La lunghezza comprende i 4 B del trasporto, 52 B della
trasformazione e 80 B della risposta oltre ai dati. I byte arrivati dopo una
discontinuità possono essere ritardati o ritrasmessi. Una ripetizione osservata
richiede sovrapposizione di intervalli già visti sullo stesso verso. La durata
di un episodio va dall'apertura del primo buco al recupero di tutti i buchi
ancora aperti. Le durate individuali possono sovrapporsi. Gli ACK osservati
all'uscita dal PC non danno il tempo in cui il NAS li riceve.
