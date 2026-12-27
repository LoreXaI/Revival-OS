# Aggiornare una raccolta BitTorrent

1. In Download Station scegli **Aggiungi torrent**, indica il file o incolla il magnet e scegli la destinazione. Nella [candidata 1.91 da 7879199](../testing/rtorrent.md#avvio-automatico-dopo-la-ricerca) puoi chiudere la pagina. Appena arrivano i metadati, il NAS avvia il download se la destinazione è libera. Per una vecchia ricerca già conclusa scegli **Avvia download**. Se la ricerca è ferma, usa [Riprova ricerca](../testing/rtorrent.md#cartella-del-magnet-inaccessibile).
2. Se la destinazione contiene dati riutilizzabili, rTorrent verifica i pezzi presenti. Se una sessione condivide i percorsi effettivi, Revival richiede conferma prima di consentire scritture e protegge le sessioni coinvolte. Una destinazione separata permette di conservare entrambe le versioni.
3. Durante la verifica, leggi separatamente il progresso del controllo e i dati riconosciuti validi. Il volume riutilizzabile deriva dal controllo dei pezzi. Il download acquisisce i pezzi mancanti.
4. Una volta completato il download, la modalità ordinaria **Standard** termina dopo la verifica nativa dei pezzi. Attiva **Verifica finale completa** se vuoi rileggere l'intera raccolta prima del completamento.

L'aggiornamento sul posto può sostituire i file della versione precedente anche se viene interrotto. **Verifica soltanto**, quando proposta, controlla i dati senza scaricare o modificare i file esistenti. Quando rimuovi una sessione sostituita, usa la rimozione della sola sessione per conservare i dati condivisi.

La dimensione della raccolta, il padding virtuale e i byte ricevuti rappresentano misure diverse. Il [collaudo del padding](../testing/rc25.md) documenta il loro confronto su un torrent sintetico. [Integrazione rTorrent](https://github.com/LoreXaI/Revival-OS/blob/main/apps/rtorrent/README.md)

Nella [candidata 1.91 dopo la 96](../testing/rtorrent.md#richieste-dei-magnet-nella-candidata-191) rTorrent può richiedere più blocchi dei metadati insieme in chiaro. Se il magnet tarda, distingui il tempo per trovare una sorgente da quello necessario per ricevere il nome e l’elenco dei file.
