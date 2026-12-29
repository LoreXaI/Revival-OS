# Chi progredisce allo zero?

Dopo la serie di profondità. Sulle console C4 D2 native 51/53 e 49/51 ultime md_done_sync durante la lettura precedono una nuova chiamata di sincronizzazione prima della consegna. Medesima direzione a D4. Non è nota la disponibilità del lettore in quell'istante.

Separare apertura del BIO ordinario, fine, risveglio, servizio del task, ritorno della lettura e fine verifica. Contare le cessioni reali ai cond_resched. Una sola yield() dopo il drenaggio per contesa, limitata al check del banco, senza attesa del consumatore, costituisce il controllo positivo di opportunità. Prevediamo un aumento del servizio prima del riempimento solo se il lettore è già eseguibile. Scartare se il p95, il tempo del lettore o il progresso MD violano il criterio del piano principale, anche in uno dei due ordini. Prima REF/C4 poi C4/REF, ordine interno inverso, contatori spenti e accesi per la cessione a D4, controllo D2 e riporto 78. Nessuna modifica di produzione.
