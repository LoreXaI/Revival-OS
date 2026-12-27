# Kirkwood K6 · quanto margine resta in C2?

**Decisione sperimentale** — Mantenere C2 con 64 descrittori TX, budget RX del kernel di 64 nella prova e 64 tentativi di refill. Nessuna installazione. Le simulazioni descrivono una sola coda e carichi finiti. Tutti i risultati precedono una cronologia ETH-T0 fisica.

| Prova | Cosa cambia | Esito |
|---|---|---|
| ML-01 | Selezione tra build | Anche conoscendo il futuro si guadagna 0% sui 144 casi riservati |
| ML-02 | 384 terne su 18 scenari | Il miglior fisso pareggia C2. Su cinque casi nuovi il limite medio è 0,524% di CPU simulata |
| NFS libero | L'albero sceglie TX 128 | Callback massima 138,56 µs contro limite 107,232 µs. Politica esclusa |
| SMB a 120 KiB | Software e CESA, 48 MiB per finestra sul NAS di B | CPU mediana del worker da 146,875 a 64,375 ms/MiB |
| SATA-06 | Due host e due LAN simulati | Nessuna autorizzazione al cambio DTB. Sulla r4 il SATA integrato rimane senza driver associato |

Tutto il risparmio teorico trovato nella griglia si ottiene già variando il solo credito TX. Il caso rTorrent mostra perché occorre misurare anche le code. Risparmia l'1,434% di CPU ma il p99 TX cresce da 291,867 a 322,070 µs. Il beneficio SMB misurato da B riguarda il provider. La fase fra produzione TX e lettura delle cause rimane da misurare.

## Materiali riproducibili

- [Protocollo, comandi e consegna A6](https://github.com/LoreXaI/Revival-OS/tree/experimental/kirkwood-sim/tools/kirkwood-sim/k6)
- [ML-01 e diagnosi](https://github.com/LoreXaI/Revival-OS/tree/5bfeb84e1419a6cafd056df096acfec58e2bac1d/tools/kirkwood-policy/diagnosis)
- [ML-02, griglia e vincoli](https://github.com/LoreXaI/Revival-OS/tree/5bfeb84e1419a6cafd056df096acfec58e2bac1d/tools/kirkwood-policy/ml02)
- [SATA-06 e recupero isolato del controller](https://github.com/LoreXaI/Revival-OS/tree/e59c357c24b91d59f337e7b0a034f603fa247321/docs/evidence/v1.91-rc1/sata-mv/k6)
