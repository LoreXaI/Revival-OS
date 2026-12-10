# Diagnostica preventiva ed energia

Revival combina i campioni SMART di ogni disco con i segnali del kernel, lo stato degli array MD, la disponibilità dei volumi e la policy dei servizi. Il risultato è un avviso motivato e, quando previsto, una protezione proporzionata alla disponibilità delle copie.

| Livello | Informazioni usate |
| --- | --- |
| **Disco e baia** | Esito SMART del firmware, temperatura, crescita di settori riallocati, pendenti o non correggibili, CRC del collegamento e timeout SCSI. Le tendenze aiutano a riconoscere degradamento e guasti già annunciati. Un CRC crescente è un indizio da verificare sul collegamento. |
| **Array** | Membri disponibili e mancanti, ridondanza residua, ricostruzione e operazioni MD in corso. Un esito SMART FAILED su un membro con un'altra copia sana genera un avviso. Quando è a rischio il primario senza ridondanza sufficiente, la stessa evidenza può sospendere i client P2P. |
| **Volume e servizio** | Mount effettivo, modalità di accesso, capacità e disponibilità. Il valutatore fornisce condizioni d'ammissione ai servizi, e lo scheduler verifica il volume e lo stato dei suoi dischi prima di avviare manutenzione. |

[Campionatore SMART](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/revival-storage-health) · [Valutatore della protezione e ridondanza](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/storage-protection/storage-protection.c)

La diagnostica è **preventiva**. Le variazioni dei contatori sono segnali di rischio e la possibilità di anticipare un guasto dipende da ciò che il disco rende osservabile. Un disco può guastarsi senza una precedente anomalia SMART visibile.

## Campionamento leggero e standby

1. **Valutazione.** Lo scheduler esistente aggiorna il riepilogo. Il controllore della ventola può chiedere allo stesso campionatore un passaggio in background a cadenza di 30 secondi. Il valutatore riusa la cache, i contatori del kernel e lo stato dei mount.
2. **Stato energetico.** Revival legge i contatori dei dispositivi e usa un controllo del modo ATA, con tipo SAT specificato. Le chiamate ravvicinate possono riusare l'ultima osservazione. L'interfaccia distingue standby confermato, stato sconosciuto, disco in rotazione e dati SMART in cache.
3. **Rinnovo completo.** Un disco in standby confermato mantiene l'ultimo campione valido. Se gira, il rinnovo privilegia l'I/O effettivo e il risveglio osservato. Durante la quiete il firmware dispone della finestra del timer nativo. Calore, nuovi timeout e alcune condizioni senza misure richiedono un aggiornamento secondo policy.

Telemetria, LCD e dashboard condividono i risultati. La presa visione aggiorna lo stato dell'episodio e la condizione diagnostica rimane finché ci sono evidenze che la sostengono. Il rapporto dettagliato mostra età del campione, rinnovo differito e quiete. Il campionamento mantiene la protezione termica con eccezioni esplicite alle letture opportunistiche. [Ventola e policy termica](thermal.md) · [Conservazione degli eventi](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/storage-events/README.md)

## Guasti, manutenzione e rientro

Il valutatore può chiedere più raffreddamento e sospendere i client rTorrent e aMule gestiti. La ripresa riguarda quelli sospesi dalla protezione, dopo un rientro stabile e con il volume primario accessibile in scrittura. La manutenzione periodica della RC25 riguarda il primario. Lo scheduler può rimandare un test se un membro è in standby. Lo spegnimento termico automatico parte disabilitato e, quando viene abilitato, richiede due campioni distinti che confermino la soglia per lo stesso disco. [Attuazione e ripresa](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/storage-protection/storage-protection-actions) · [Scheduler di manutenzione](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/storage-maintenance/revival-storage-maintenance)

### Turni e disponibilità del NAS

Gli orari UTC indicano quando il lavoro diventa dovuto. Lo scheduler conserva un turno in attesa per ciascun controllo e cerca un’occasione utile anche dopo l’ora preferita o un riavvio. I dischi devono già girare. I lavori sul primario procedono uno alla volta e SMART controlla un membro alla volta. Se il breve accumula due giorni di ritardo, o uno dei mensili sette, compare un avviso e il turno resta visibile. I controlli di ammissione continuano ad applicarsi.

La vista **Archiviazione → Manutenzione** distingue l’ultimo tentativo, l’ultimo esito verificato e la data dell’ultimo successo. Un’interruzione o un risultato non verificato può dare luogo a una riprova dopo la quiete. Una discrepanza RAID o un self-test fallito richiede attenzione. Il controllo RAID confronta le copie del mirror. Il kernel può riscrivere un settore in risposta a un errore di lettura. Una protezione attiva può interrompere il check avviato da Revival quando l’osservatore ne conferma ancora l’identità. In caso di attribuzione incerta, un arresto può attendere che Linux MD termini il check.

I test SMART di fondo possono convivere con l’uso ordinario. In ARM926, con un check RAID1 sano, i listener Samba e NFS già attivi hanno continuato a servire accessi anche da nuove connessioni. Alcuni nuovi avvii o riavvii dei servizi aspettano una condizione idonea. Lo stato osservato si consulta in **Stato dei servizi**, raggiungibile da Manutenzione per gli amministratori. La latenza sotto contesa e l’impatto sui dischi fisici richiedono un banco TS‑419P+. [Audit, piano e perimetro di qualificazione](https://github.com/LoreXaI/Revival-OS/blob/main/docs/evidence/storage-native/maintenance-audit.md)

La [scheda delle misure](../testing/performance.md#diagnostica-storage-e-standby) riporta i risultati osservati sulla RC25 con SMART opportunistico. Sulla revisione finale è documentato il nuovo stato di quiete termica. La verifica del ciclo completo di standby e della discesa della ventola sulla revisione finale resta aperta.

## Inventario passivo e usura meccanica

L'audit RC25 ha recuperato modello, firmware e capacità dei WD20EARX dalla copia di IDENTIFY già conservata da libata. La finestra fisica passiva ha usato i contatori a blocchi e la cache energetica di Revival. Il contatore di parcheggio delle testine è aumentato mentre Start/Stop è rimasto fermo. I due indicatori descrivono fenomeni diversi. Confronta il loro incremento solo fra acquisizioni SMART effettive e registra separatamente quiete, traffico e risvegli. L'energia consumata richiede una misura elettrica. [Audit ATA e serie storiche](https://github.com/LoreXaI/Revival-OS/blob/main/docs/evidence/storage-native/ata.md) · [Finestra fisica sulla RC25 in servizio](https://github.com/LoreXaI/Revival-OS/blob/main/docs/evidence/storage-native/README.md#finestra-passiva-sul-nas)
