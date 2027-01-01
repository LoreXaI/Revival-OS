# RAID1-READ-03C · Allocazione opportunistica

[Domanda e criteri](PLAN.md) · [Dossier](../../wiki/docs/testing/raid1-read-03.md) · [Basi ARM926 e Kirkwood](../raid1-read-03b/README.md).

## Cosa cambia

La lettura a partire dalla pagina marcata I finisce al più a I+32 esclusa nella singola chiamata ammessa. COMPACT chiede il lotto successivo a I+32. Le prime 32 pagine del lotto conservano tutti i flag nativi. Per le sole posizioni successive si maschera __GFP_DIRECT_RECLAIM prima di filemap_alloc_folio e filemap_add_folio. Si contano le posizioni logiche anche se una parte della finestra è presente. Nessun cambiamento a file_ra_state rispetto a COMPACT, nessuna nuova soglia. Il 9 conserva la congiunzione free/inactive, il 10 la rimuove. Il controllo 8 esegue la politica congelata con le stesse sonde dei concorrenti. L'interfaccia esportata page_cache_ra_unbounded resta invariata.

Le patch automatiche partono dalla H3 originale e sono alternative. Le sonde e le iniezioni esistono solo nel guest. Non includere la build trial in un firmware. Gli unici oggetti Kirkwood nuovi sono mm/readahead.o per i confronti. Nessun nuovo pacchetto da installare.

## Strumenti e attribuzione

Le righe RA conservano lo schema precedente, con contatori cumulativi. RC aggiunge una seconda lettura di 88 byte ai medesimi bordi. rc_edges in guest.json indica l'ordine dei campi. I valori sono istantanee del file fissato dalla prova. Il campionamento finale può precedere una READ speculativa ancora in volo.

- prefix conta i folio aggiunti nella parte nativa delle concessioni. added conta soltanto i folio aggiunti nel supplemento. resident si riferisce ai salti su pagine presenti nel supplemento. no_direct conta i tentativi con il bit tolto, inclusi i fallimenti. partial e full distinguono una fermata anticipata nel ciclo da una scansione completa. Full può includere pagine residenti.
- used conteggia una volta per inserimento il primo riscontro di byte copiati in buffered o passati alla pipe in splice per il medesimo mapping e indice. Si usa una bitmap temporanea del solo intervallo di prova. Una nuova inserzione allo stesso indice invalida la precedente (recycled). Valido sui file immutabili in lettura di questa fixture. La consegna server non dimostra consumo da parte dell'applicazione remota. Le pagine non osservate all'ultimo bordo non sono necessariamente perse.
- direct_native conta ingressi in try_to_free_pages nella normale allocazione e inserzione del percorso ra_submit su quel mapping, direct_prefix nel prefisso della crescita, direct_extra nell'allocazione supplementare e direct_insert durante l'inserimento supplementare. direct_fallback comprende l'intera chiamata filemap_create_folio dopo un miss persistente. Le chiamate indirette entro questi intervalli seguono il task. Quattro slot per guest UP PREEMPT_NONE isolato senza nidificazione sullo stesso file, perdita di slot invalidante per tale attribuzione. Nessuna inclusione nel codice ordinario.
- pgscan_direct e pgscan_kswapd contano pagine scansionate nel guest intero. allocstall_normal e allocstall_movable sono eventi, non tempi di attesa. I totali includono client loopback, server, traffico e altri cammini. Il conteggio per task non è additivo ai totali VM. Il numero di ingressi può differire dai conteggi di zona. pgscan non è una misura CPU.
- I guasti 11, 12, 13 simulano una mancata allocazione a 32, 80 e 100 nel primo lotto disponibile da 128. Il 14 simula -ENOMEM a 64 al posto della chiamata a filemap_add_folio, senza danneggiare alcun albero. Verifica il chiamante, non induce realmente un errore interno di XArray. Nessun marcatore aggiunto a posteriori. In resident si caricano prima due pagine precise. La prefase sparsa di fault con modo 9 spezza la formazione del credito, quindi non basta da sola per verificare il marcatore residente.
- Su stress, 1, 2 e 3 sono identificatori interni di check MD, 228 MiB anonimi e EIO sintetico. La colonna KiB a zero segnala un caso funzionale. In guest.json states riporta i bordi utili. I totali di pressione includono la ripresa. Per le prove lunghe il cronometro include la verifica integrale.

## Riproduzione

Dalla radice del ramo sperimentale, Python 3.11 o successivo. Replay dei campioni congelati senza rete.

```bash
e=wiki/docs/testing/evidence/raid1-read-03/opportunity-v1
(cd "$e" && sha256sum -c SHA256SUMS.txt)
python3 -B tools/raid1-read-03c/checks.py
```

Per il laboratorio privato recuperare R, W, L, F e GCFG come in 03B, B è l'archivio c-b immutato e C una nuova directory assoluta. Impostare nice 19 e serializzare i guest. Solo dischi sintetici temporanei QEMU con -nic none. Non eseguire i frammenti di test guest sul sistema ospite.

```bash
set -euo pipefail
umask 077
export R W L F B C SOURCE="$C/source"
T="$W/tools/raid1-read-03c"
P="$W/tools/raid1-read-03b"
mkdir "$C"
nice -n 19 bash "$P/source.sh" "$F/kernel/target" "$C"
python3 -B "$P/compact.py" "$C" trial
nice -n 19 bash "$P/build.sh" "$C/guest" guest "$GCFG"
python3 -B "$T/variant.py" "$C"
nice -n 19 bash "$P/build.sh" "$C/guest" guest "$GCFG"
for setname in fault cross resident guard lean reverse stock; do
    nice -n 19 python3 -B "$T/replay.py" "$C/guest" "$C/$setname" "$setname"
done
python3 -B "$T/report.py" "$C" "$C/public" fault cross resident guard lean reverse stock
python3 -B "$T/contrast.py" "$C/public/guest.json" > "$C/public/contrast.json"
nice -n 19 python3 -B "$T/objects.py" "$B/micro/kernel/target" "$C/series" "$C/public"
```

La riduzione verifica le impronte del kernel e della p1, le ricevute e i contenuti. La prima build riproduce e0160017 e la seconda d436ba12. Una nuova esecuzione può avere durate, collisioni e bordi differenti. Gli assert numerici del replay pubblico riguardano il solo deposito congelato. I test su ARM926 non certificano la latenza del Feroceon.
