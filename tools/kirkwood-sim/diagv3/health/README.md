# Quando [UU] nasconde una copia incompleta?

**La candidata 1.91 a [2d720e8f](https://github.com/LoreXaI/Revival-OS/tree/2d720e8f43df65148a85bc1719ab9c9977767f2a) può mostrare “RAID Regolare” con settori esclusi su un membro.**
Dopo il riassemblaggio spariscono i flag transitori. Resta la segnalazione
negli intervalli MD. Una verifica esatta di `state == in_sync` non basta.
Risultato di classificazione su fixture sintetica. Nessuna modifica alla
candidata, nessun accesso a dischi, registri operativi o servizi del NAS.

## Cosa si trasferisce dal guest?

[Osservazioni g13](../../../../wiki/docs/testing/evidence/diag-v3/v2/residual.json)
su ARM926, RAID1 metadata 1.0, due membri da 130944 settori dati.
A fronte di [UU], degraded 0, idle, errors e mismatch_cnt a zero, lo slot 0
riporta `in_sync,write_error,want_replacement`. Dopo riassemblaggio e al
riavvio in sola lettura o scrittura rimane `in_sync`. Le 15 righe da 128
settori e le 4 da 512 + 512 + 512 + 384 descrivono **lo stesso intervallo
[32768, 34688)**, 1920 settori da 512 B, 960 KiB. La lista non confermata è
vuota. Non sommare versioni successive, non confondere settori MD con
settori del disco padre. La lettura valida dalla copia superstite non
certifica i dati sulla copia difettosa. Il ricambio successivo ha liste
vuote. Nessuna simulazione di perdita dell'alimentazione.

[Proiezione sulla candidata](../../../../wiki/docs/testing/evidence/diag-v3/v2/health.json)
con provenienza e impronte. Le osservazioni del guest alimentano una
topologia ATA sintetica già montata e riconosciuta. La fixture esistente
usa md7 e sdb3 come slot 0, anziché md0 e sdd3. Il profilo di protezione
e le viste sono esercitati separatamente. Le righe RO e RW ipotizzano
ciascun montaggio, senza asserire che il boot della candidata lo ammetta.

| Controllo | Coppia senza intervalli | Errore visibile | Riapertura con intervalli |
| --- | --- | --- | --- |
| Campionatore termico | C, healthy | delega shell completa, healthy | C, healthy |
| Campionatore shell | healthy | healthy | healthy |
| Protezione, mancanti / tolleranza nominale | 0 / 1 | 0 / 1 | 0 / 1 |
| Sintesi / ruolo baia | Regolare / Sincronizzato | Regolare / Sincronizzato | Regolare / Sincronizzato |
| Topologia manutenzione e membri per chiusura | accettati | rifiutati | accettati |
| Metadati boot e passaggio RW resync | accettati | rifiutati | rifiutati |
| Metadati con opzione cold | accettati | accettati | accettati |

### Perché le decisioni divergono?

* In buildroot/full-system, `storage-health-native/health.c`, member e
  ordinary richiedono lo stato esatto. La delega full rigenerata da
  generate.py riusa `revival-storage-health`, che decide healthy con
  0 e idle prima di ata_member. Il membro escluso dal percorso primario
  può rientrare fra i dischi aggiuntivi sul 7042. Lo conferma thermal_disks.
* In `storage-protection/storage-protection.c` sono eseguite le funzioni
  nominal_tolerance e array_observations con i loro lettori. La capacità
  teorica di perdere un membro non vale per il tratto con una sola copia.
  In evaluate la decisione SMART usa anche remaining. Né i gate completi
  né una transizione dei servizi sono stati eseguiti.
* In ui/phase4, raidSummary di observer.js è provata su campione recente.
  Le espressioni di storage-smart.js con due SMART buoni e recenti e senza
  altri allarmi danno good in RW e attention in RO per il mount.
  view-storage-recovery.js privilegia in_sync. Il dettaglio di settings.js
  mostra anche “Errore di scrittura” e “Da sostituire” solo finché presenti.
  read_array_members di storage-layout.c fornisce lo stato senza le liste.
  Prova della logica JavaScript, senza rendering o acquisizioni aggiuntive.
* topology del pianificatore usa ata_member. In storage-layout,
  verify_active_members complete verifica anche slot, offset, identità
  e metadati con examine_member ordinario. La Feature Map 0x8 non blocca
  questo controllo. finish_replacement conserva ulteriori precondizioni
  e la prova del superstite prima della scrittura. Nessuna chiusura reale
  o cancellazione del marcatore nel replay. Il ramo boot di examine_member
  e il filtro dei metadati di member_events in revival-raid-read-write
  respingono 0x8. Mantenere tali difese.

## Correzione minima proposta, da qualificare

1. Un solo lettore in C per le osservazioni dei due membri già identificati.
   Riutilizzarlo nei percorsi nativi e tramite adattatore shell. Leggere
   sotto la custodia già prevista gli attributi state, bad_blocks e
   unacknowledged_bad_blocks. Verificare identità, slot e generazione
   fino all'uso. Distinguere EOF senza righe da errore di apertura o lettura.
   Basta il primo segnale per il veto. Una lista troncata non prova l'assenza
   di altri intervalli. Evitare comandi ATA, letture dati o interrogazioni
   periodiche aggiuntive dalla UI.
2. Conservare separatamente disponibilità del mount, degraded reale,
   ridondanza e verifica dei dati. Con flag d'errore o lista non vuota
   esporre rischio, membro e motivazione anche nel riepilogo. Non accreditare
   tolleranza piena alla protezione. Osservazioni incomplete restano ignote.
   Non dichiarare corruzione del volume o comandare lo spegnimento da questi
   soli segnali. Conservare osservazione termica e regole sugli altri rischi.
3. Prima di nuovi lavori ordinari e prima di accettare il ricambio,
   richiedere assenza di veti sui due membri, a parità di identità e con
   tutte le garanzie già presenti. Mantenere disponibile il recupero
   esplicito controllato. In dubbio conservare intento e prove, senza
   cancellare liste, invalidare membri, riscrivere metadati o modificare
   automaticamente il mount. Riesaminare il ricambio sano anche al riavvio.
   Il riferimento Python proposed è limitato ai due membri stabili.
   no_member_veto non costituisce un'autorizzazione.

## Replay senza banco

Da tools/kirkwood-sim, con Python, BusyBox, Node e cc host con UBSan,
repository locale contenente il commit fissato e /dev/shm eseguibile.

```sh
python3 -B -m unittest diagv3.health.test_health
python3 -B -m diagv3.health.replay "$(git rev-parse --show-toplevel)" --verify ../../wiki/docs/testing/evidence/diag-v3/v2/health.json
```

Il secondo comando estrae con git show solo i file indicati. Riusa la
preparazione di test-thermal.py e test-storage-health.py adattando il
controllo del prefisso /dev/shm, registra il passaggio per full e conserva
lock e strumenti fittizi. Il finto mdadm fornisce solo testo sintetico.
La verifica del nodo in manutenzione usa i file della fixture. Si eseguono
solo le funzioni indicate. Le prove negative coprono omissioni, dati
malformati, limite di pagina, sovrapposizioni e flag isolati. Riaprire
sulla correzione della candidata con nuova impronta e confronto separato
dei consumatori. Questo estratto conserva la regressione originaria.
