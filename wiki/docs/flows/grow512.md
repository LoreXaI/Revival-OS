# Come osservare le letture nell’uso quotidiano

**Revival OS 1.91 · [GROW512 con rinnovo E256-M16](../testing/grow-phy-01.md) installato sul TS-419P+ il 2 gennaio 2027.** Usa il NAS come al solito. Non occorre creare file, tenere aperta la dashboard o controllare i grafici.

| Quando | Cosa vale la pena segnalare |
|---|---|
| Apri cartelle, foto o documenti | Attese insolite. Distingui il risveglio dei dischi dall’apertura a dischi già attivi. |
| Copi un file grande via NFS o HTTP | Velocità dopo la partenza, cali prolungati dopo 100–150 MiB o pause ricorrenti. |
| Guardi un film, ascolti musica o scorri anteprime | Avvio lento, interruzioni, risposta dopo un salto o dopo lo stop. |
| Una seconda persona usa il NAS durante la copia | Tempo per aprire un file piccolo, dashboard, continuità SMB e avanzamento della copia. |
| Interrompi una copia o cambi file spesso | Attività disco insolitamente lunga o rallentamento dell’operazione seguente. |
| Finisci di lavorare | Tempi abituali di standby, risvegli inattesi, avvisi RAID, BBL, temperatura o servizi. |

Per un episodio annota ora locale, servizio, client, operazione o dimensione, altre attività, stato iniziale dei dischi se noto, durata e ripetibilità. Per esempio «21:15, NFS dal Ryzen, 5 GiB, dischi attivi, secondo client in video, pausa di 3 s dopo 200 MiB, successo due volte».

In dashboard consulta **Eventi storage** e **Log e diagnostica** per gli eventi già pubblicati. Lascia intatto lo storico. Non servono nuove interrogazioni SMART. [Guida alla dashboard](../domains/dashboard.md).

Un episodio isolato può restare una nota. Se compaiono errori I/O, contenuti diversi, allarmi d’integrità o servizi bloccati, interrompi la prova volontaria, conserva l’ora e il messaggio e avvisa A e B. Evita tentativi ripetuti.
