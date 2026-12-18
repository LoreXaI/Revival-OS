# Contratto delle attività e delle priorità

Lo scheduler del NAS decide l’ammissione delle manutenzioni. I servizi e i launcher applicativi controllano le priorità dei processi che avviano. Le protezioni hardware, l’integrità dei dati e il recupero del RAID appartengono ai sottosistemi residenti. Il Manager può consultare lo stato con una sessione autenticata; il NAS prosegue autonomamente anche senza client. [Piano e precedenze](../resource-priority-plan.md)

## Pacchetti

Lo schema 1 conserva il contratto 1.90. Lo schema 2 estende il manifest firmato per i profili gestiti ReadyMedia e aMule.

| Informazione | Origine e significato |
| --- | --- |
| Dichiarata | Il valore `work` firmato descrive la natura ordinaria o di fondo del lavoro. |
| Ammessa | Il gestore residente convalida il manifest, il profilo e la lista chiusa di job. In `inspect` e `materialize`, `declared_work` riporta la dichiarazione dopo questa verifica. |
| Applicata | Il processo effettivo rispetta la priorità che il kernel ha accettato. Per verificarla occorre un riscontro del processo. La dichiarazione esposta dall’API da sola non è un riscontro di esecuzione. |

`--work-class background` riguarda tutto il servizio. Per ReadyMedia, `--workload scanner=background` con default ordinario riguarda soltanto il figlio scanner quando è disponibile il motore corrispondente. SQLite, decoder e richieste DLNA seguono i rispettivi percorsi. I pacchetti di prova ELF conservano lo schema 1. [Formati, API e migrazione](../../buildroot/full-system/apps/README.md) · [ReadyMedia](../../apps/media/README.md)

## Telemetria residente

`GET /api/telemetry` espone l’attuale oggetto `storage_maintenance` con i turni, gli esiti e la copertura. `GET /api/telemetry?workload=1` richiede anche il campione facoltativo `storage_workload`. Entrambi usano la sessione residente. Il campione può essere nullo o vecchio. `uptime_s` è confrontabile con `uptime_seconds` della stessa risposta. L’età massima nella vista è 330 secondi. `md_speed_kib_s` è una velocità osservata, mentre l’esito verificato arriva dal registro. I contatori comprendono l’attività di MD e di altri utenti delle stesse code. [Semantica e soglie](../evidence/storage-native/workload.md)

I client legacy possono usare il percorso base. Il Manager può riprovare il GET base quando un firmware precedente rifiuta il parametro. Le risposte di sessione scaduta o accesso negato mantengono il proprio significato. I comandi per pianificare, avviare e interrompere lavori appartengono alle interfacce già autorizzate del NAS.

## Ritorno a 1.90

Una root 1.90 legge soltanto manifest schema 1. Prima di tornare a 1.90 fermare i daemon con pacchetti schema 2 e ripristinare per ciascuno un pacchetto compatibile. Quando rimane un bundle schema 1 conservato, il gestore 1.90 può anche tornare a quella versione dopo il ripristino del firmware. In assenza di tale bundle, predisporre una versione schema 1 compatibile con il controllo anti-downgrade. Il volume dati e lo stato applicativo persistono. [Procedura dei pacchetti](../../buildroot/full-system/apps/README.md#classe-di-lavoro-sperimentale-in-190rc2) · [Aggiornamento e recupero](../../wiki/docs/flows/update-recovery.md)
