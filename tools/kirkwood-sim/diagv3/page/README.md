# Cessione delle pagine RPC · vincoli di composizione

[Kit di convergenza](../../asym01/convergence/README.md).
La prima composizione diagnostica non abilita RX-PAGE. Per riprodurre le
verifiche da questa directory con gli oggetti Git della candidata eseguire

```sh
python3 -B audit.py
python3 -B audit.py --lab "$LAB"
```

La seconda invocazione richiede i depositi locali di H3 e dei prototipi.
Controlla i simboli GLOBAL, l'esportazione GPL, la provenienza di ogni
import, la configurazione e il vermagic. La risoluzione statica dei simboli
non sostituisce un caricamento reale. Ripetere l'audit per ciascuna immagine
con i rispettivi oggetti. La modalità 24 rimane esclusa dal confronto.

* Il controllo 20 separa il prefisso XDR e mantiene la copia. Per confrontare
  23 occorre una sorella da qualificare con nuovi built-in e moduli coerenti,
  eventuali simboli aggiunti dai fornitori, caricamento nell'ordine delle
  dipendenze e ricevuta dei moduli effettivi. H3 e le due composizioni
  v3 mantengono lo stesso catalogo e Module.symvers. Non esiste un profilo
  runtime 23 in queste immagini. Non sostituire i moduli in servizio.
* Conservare N256, due worker, file nuovi e troncati, estensione, buchi
  alternati, riscrittura ed offset dispari. La prova in RAM richiede un solo
  export temporaneo e il drenaggio di quello nativo, osservazione di tutti
  i worker, assenza di altri client, prefisso rilevato a 128 B, dose
  16 MiB + 37, fsync e confronto completo da entrambi i lati. Rifiutare
  il cambio in corsa e provare anche interruzione, concorrenza, memoria
  scarsa e mancato reintegro prima dell'ammissione. Il numero di pagine
  adottate non misura il costo netto del reintegro.
* La prova 25 su ext4 resta separata. Il modulo ext4 appartiene anche al
  percorso di avvio USB dal cpio. Servono area sacrificabile, dipendenze
  di boot coerenti e ripristino indipendente. Sul solo guest verificare
  writer concorrenti e troncamento, errore parziale e guasto I/O, arresto
  durante writeback, immagine clonata prima del replay, recupero del
  journal, controllo offline e successivo mount in sola lettura. Usare
  contenuto distinto per offset e generazione. Controllare tutto il prefisso
  confermato da fsync separando quanto era ancora in volo. Il vecchio test
  ENOSPC con riserva e rimontaggio pulito non prova il recupero da crash.

I difetti di integrazione sono una ragione sufficiente per fermare
l'ammissione fisica. Nessun errore viene interpretato come prova che la
cessione sia più lenta. Occorrono dati indipendenti sul costo locale per
pagina, sul numero di tentativi inutili e sul servizio di entrambi i worker.
