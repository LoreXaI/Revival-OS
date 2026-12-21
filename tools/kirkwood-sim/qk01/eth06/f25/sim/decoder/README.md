# F2.5 · Decodifica della banca poll

Il modulo legge offline una **singola** banca congelata. Richiede pagina testuale iniziale v4 e dati binari cronologici della stessa generazione, più capacità e modalità effettiva di quella banca. Python 3.10+, sola libreria standard.

```sh
python3 -B -m unittest -v test_poll_decode
python3 -B poll_decode.py page0.txt records.bin --capacity 4096 --circular >decoded.json
```

Omettere `--circular` per il lineare, anche sul banco statico 256 quando l'altro banco è dinamico circolare. Le geometrie dinamiche previste sono 4096, 16384, 32768 e 65536. API `capture(meta, payload, capacity, circular)` con testo ASCII completo terminato da LF, bytes, int e bool. In caso di discordanza solleva ValueError. L'output contiene dati relativi alla sessione e resta locale fino alla riduzione anonima.

ABI ARM32 little endian. Un record da 184 B ha otto u64 a 0, sette u32 a 64, reason u32 a 92, due cause da 32 a 96 e 128, quattro u32 a 160, returned u64 a 176. Reason 1–6 nell'ordine zero, both, tx, refill, budget, write. Ogni causa esporta main_ns ed ext_ns, poi raw, masked, ext e quattro byte zero. Se reads è dispari e maggiore di uno, la penultima causa occupa lo slot 1 e la più recente lo 0. Le cause precedenti sono contate e prive di dettaglio. Si verifica anche il padding delle cause inutilizzate.

Si confrontano le prime min(2, saved) righe con la stessa proiezione testuale del driver, poi l'intero flusso con conteggi e vincoli derivati dai decoder v4 di ETH-T0. Per passo s, sel = ceil(seen/s), saved = min(sel,capacity), lost = sel−saved. La prima posizione ha ID 1 in lineare o 1+s×lost in circolare. La dicitura all_selected consente poll saltati per passo. I controlli comprendono crediti, cause, monotonia locale con uguaglianze, ordine e presenza delle letture, esito di completamento anche negato, contabilità DMA, TX, RX e lock. Le somme campionarie sono limiti inferiori quando mancano poll. Un ramo senza write conserva null per i campi non osservabili.

I test verificano anche banca vuota, saturazione con passo 5, inversione head/tail, tagli, dati in eccesso, conteggi errati, motivo ignoto, padding, discordanza con pagina zero e corruzioni successive. La proiezione di due righe non autentica il resto. Un altro frammento internamente coerente potrebbe superare i controlli. Fissare esternamente le impronte del kernel e della coppia di file, l'identità delle porte, capacità, passi, stato congelato e assenza di riarmo fra i prelievi. Senza saturazione i byte non distinguono da soli la modalità. Il decoder non dimostra l'origine fisica, la risoluzione del clock, il corretto accoppiamento con la traccia eventi o l'assenza di perturbazione.
