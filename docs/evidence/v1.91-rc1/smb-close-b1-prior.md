# B1 · Previsione prima della verifica del backend

Base pulita e separata `f5d0fb125865539cc2de4867d8305f29dbcf39e2`. La soglia del selettore e i risultati storici erano già noti dal mandato.

**Prevedo l'esito 3 e l'esclusione di H.** Mi aspetto che il percorso mantenuto capace di alimentare un solo CCM a porzioni sia software, mentre l'interfaccia disponibile per l'acceleratore non esponga uno stato CCM riutilizzabile su porzioni della stessa risposta. Mi aspetto che il selettore automatico ammetta 122.960 B ma escluda 131.152 e 8.388.688 B prima dell'invio.

**Confutazione.** Verificare sorgenti e ABI effettive, vettore pubblico su ARM, configurazione e driver, poi chiedere a B0 l'attribuzione diretta per taglia. Un solo successo CESA sul messaggio pieno oltre soglia smentisce il pronostico sul selettore. Per riaprire H occorre un percorso mantenuto riproducibile, una sola operazione corretta su vettori fino a 8.388.688 B, provider effettivo provato e memoria addizionale limitata anche nel kernel, incluse pagine trattenute. Se occorre solo una diversa configurazione di sistema documentabile, classificare separatamente l'esito 2. Un risultato su QEMU o una variazione di IRQ non confermano il provider fisico.
