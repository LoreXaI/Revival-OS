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

In **Archiviazione → Manutenzione** si possono pianificare il test SMART breve settimanale, il test SMART esteso mensile e la verifica mensile del RAID1 primario. I tre controlli partono disabilitati. Gli orari sono in UTC. Se il NAS resta spento per più appuntamenti, alla riaccensione Revival conserva un solo turno per controllo e calcola il ritardo dal primo appuntamento perso.

| Tempo dal turno previsto | Quando può iniziare il lavoro |
| --- | --- |
| Prima ora | Revival cerca un intervallo senza letture o scritture sui due dischi. Per SMART esteso e verifica RAID controlla anche CPU e rete. |
| Dopo la prima ora | Può bastare un’attività leggera. Per SMART esteso e verifica RAID restano valide le soglie configurate di CPU e traffico di rete. |
| Da due giorni per SMART breve, da sette per SMART esteso e RAID | Compare un avviso. Il lavoro può partire anche sotto carico se le richieste ai dischi avanzano. Le soglie di CPU e rete cessano di rinviare l’avvio. |

Revival verifica le condizioni due volte a distanza di almeno cinque minuti. Per stimare il carico legge i [contatori di Linux](https://docs.kernel.org/6.12/block/stat.html) durante due secondi. Dopo la prima ora considera leggera l’attività se ogni disco resta occupato per meno di un secondo e il tempo cumulato delle richieste resta sotto i due secondi. Se i contatori sono incoerenti o le richieste restano ferme, il lavoro viene rinviato anche in ritardo.

I lavori procedono uno alla volta e SMART controlla un membro alla volta. Entrambi i dischi devono già girare. Se uno è in standby, il turno aspetta il risveglio naturale anche dopo l’avviso. Una ricostruzione RAID, una protezione attiva o un’identità incerta impediscono l’avvio. Dopo la prima ora serve anche una valutazione recente delle protezioni. I test SMART in background possono durare più a lungo durante i trasferimenti. [Regole dello scheduler](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/storage-maintenance/revival-storage-maintenance) · [Test in background di smartctl](https://manpages.debian.org/bookworm/smartmontools/smartctl.8.en.html)

**In attesa di verifica** indica che Revival deve ancora confermare l’esito. Per esempio, un disco può essere tornato in standby dopo il test. Al risveglio, se il NAS è ancora nello stesso avvio, Revival confronta il registro SMART con quello raccolto prima del test. Il conteggio passa a **1/2** quando il primo disco ha superato la prova e a **2/2** quando anche il secondo l’ha superata. La tabella distingue l’ultimo tentativo, l’ultimo esito verificato e la data dell’ultimo successo. Un’interruzione o un esito incerto consente una riprova automatica dopo almeno 30 minuti e una nuova verifica delle condizioni di avvio.

Una discrepanza RAID o un self-test fallito richiede attenzione. Il controllo RAID richiede il volume in scrittura e confronta le copie del mirror. Il kernel può riscrivere un settore in risposta a un errore di lettura. Una protezione attiva può interrompere il controllo avviato da Revival quando l’osservatore ne conferma ancora l’identità. Se il controllo in corso sul primario ha origine incerta, l’arresto ordinato si ferma prima di disattivare i servizi. Si può riprovare al termine del controllo. [Funzionamento di Linux MD](https://docs.kernel.org/6.12/admin-guide/md.html)

I test SMART di fondo possono convivere con l’uso ordinario. In ARM926, con un check RAID1 sano, i listener Samba e NFS già attivi hanno continuato a servire accessi anche da nuove connessioni. Alcuni nuovi avvii o riavvii dei servizi aspettano una condizione idonea. Lo stato osservato si consulta in **Stato dei servizi**, raggiungibile da Manutenzione per gli amministratori. La latenza sotto contesa e l’impatto sui dischi fisici richiedono un banco TS‑419P+. [Audit, piano e perimetro di qualificazione](https://github.com/LoreXaI/Revival-OS/blob/main/docs/evidence/storage-native/maintenance-audit.md)

La [scheda delle misure](../testing/performance.md#diagnostica-storage-e-standby) riporta i risultati osservati sulla RC25 con SMART opportunistico. Sulla revisione finale è documentato il nuovo stato di quiete termica. La verifica del ciclo completo di standby e della discesa della ventola sulla revisione finale resta aperta.

## Inventario passivo e usura meccanica

Conserva l’inventario iniziale per confrontare modello, firmware, capacità e geometria nel tempo. Puoi rieseguirlo quando sostituisci un disco o aggiorni il firmware. Linux usa identificatori persistenti per riconoscere i dispositivi anche se cambia il nome di assegnazione. Con lo stesso principio, smartd conserva lo storico per unità attraverso i riavvii. Revival conserva le misure associate all’identità e verifica la disponibilità attuale prima di ogni operazione. [Raccoglitore Discovery](https://github.com/LoreXaI/Revival-OS/tree/main/kit/storage-discovery) · [Identificatori persistenti di udev](https://kernel.googlesource.com/pub/scm/linux/hotplug/udev/+/master/rules/60-persistent-storage.rules) · [Stato per disco di smartd](https://manpages.debian.org/bookworm/smartmontools/smartd.8.en.html)

Per identificare un disco in standby si può leggere la copia di ATA IDENTIFY che Linux mantiene in memoria ed espone tramite `sysfs`. Descrive le capacità dichiarate dal dispositivo. Per conoscere la temperatura e l’esito delle prove occorre un campione SMART con la sua data. [Copia di IDENTIFY in libata](https://github.com/torvalds/linux/blob/v6.12/drivers/ata/libata-transport.c#L406-L422)

Quando il kernel espone un identificatore WWID valido e univoco fra i dischi osservati, il campionatore usa la sua impronta SHA-256 per collegare lo storico al disco anche se cambia il nome `/dev/sdX`. Prima di avviare un lavoro lo scheduler verifica il volume montato e i ruoli dei due membri. Per attribuire un risultato confronta l’identificativo dell’avvio e i numeri di sequenza `diskseq` dell’array e dei due dischi. Se un disco viene sostituito, il nuovo membro deve essere verificato a sua volta. [WWID in Linux](https://github.com/torvalds/linux/blob/v6.12/drivers/scsi/scsi_sysfs.c#L992-L1005) · [Identità del disco in Revival](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/revival-storage-health#L205-L228) · [Verifica dei membri](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/storage-policy/storage-topology.sh)

L'audit RC25 ha recuperato modello, firmware e capacità dei WD20EARX dalla copia di IDENTIFY già conservata da libata. La finestra fisica passiva ha usato i contatori a blocchi e la cache energetica di Revival. Il contatore di parcheggio delle testine è aumentato mentre Start/Stop è rimasto fermo. I due indicatori descrivono fenomeni diversi. Confronta il loro incremento solo fra acquisizioni SMART effettive e registra separatamente quiete, traffico e risvegli. L'energia consumata richiede una misura elettrica. [Audit ATA e serie storiche](https://github.com/LoreXaI/Revival-OS/blob/main/docs/evidence/storage-native/ata.md) · [Finestra fisica sulla RC25 in servizio](https://github.com/LoreXaI/Revival-OS/blob/main/docs/evidence/storage-native/README.md#finestra-passiva-sul-nas)
