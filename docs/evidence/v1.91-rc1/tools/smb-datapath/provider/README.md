# AES-128-CCM su r4 · verifica del provider

**Conservare il backend qualificato.** I due profili LCD della r4 non espongono AES-CCM hardware per un messaggio intero. Nettle supporta una singola operazione software a lunghezza nota divisa in lotti. Questo risultato consente di isolare l'esperimento sulle copie TX. Non misura il tempo CPU risparmiato sul Kirkwood.

## S0 · percorso della risposta

- Nell'immagine r4 verificata, Samba 4.22.11 isolato ha una dipendenza ELF assoluta da `/usr/lib/revival/samba-cesa/libgnutls.so.30`. GnuTLS privata riporta 3.8.13 in ARM926. `libnettle.so.8.10` coincide per SHA-256 con la [build ARMv5 di Nettle 3.10.1](../../../../protocol-efficiency/armv5.md). Il preflight fisico ha trovato sia nel processo principale del listener isolato sia nel worker la libreria privata, Nettle e `libhogweed.so.6.10`. Il mapping da solo non identifica il percorso di una risposta.
- [Samba e GnuTLS](../../../smb-datapath.md) passano per `gnutls_aead_cipher_encryptv2`. La raccolta dei vettori precede `wrap_nettle_cipher_aead_encrypt`. Il [generatore](../../../../../../cesa/smb-ccm-transform-lab/prepare.py) incorpora la [fixture](../../../../../../cesa/src/ccm-batch-fixture.c) con le opzioni riportate in [verify.sh](verify.sh). L'output coincide con il sorgente generato archiviato. La prova verifica separatamente l'ELF distribuito e il sorgente rigenerato. Non ricompila la libreria per dimostrare l'identità binaria.
- Con la [selezione privata](../../../../../../buildroot/full-system/revival-smb-read-only) e `REVIVAL_CCM_LAB=afalg`, fuori dalla modalità FIPS il backend tenta due socket `skcipher` per chiave, dedicati ai driver `mv-ecb-aes` e `mv-cbc-aes`. Il profilo richiede nonce di 11 B, dati associati di 32 B, tag di 16 B e messaggio lungo al massimo 131.072 B. Per forma incompatibile, indisponibilità o contesa torna al software. Per i READ da 8.388.688 B il controllo di lunghezza esclude i due invii. La funzione `_ccm_encrypt` usa `nettle_ccm_encrypt_message`. Il tag rimane unico.
- Nel backend esistente gli array statici di lavoro occupano 131.136 B, 131.088 B e 131.072 B, rispettivamente per CBC, ECB e plaintext privato RX. Il lock evita l'uso simultaneo. Il temporaneo vettoriale GnuTLS è distinto. Un invio corto o fallito chiude il socket operativo e il TX qualificato ripiega sul software. La ricezione sul socket operativo usa `MSG_WAITALL`. Queste proprietà non qualificano una trasformazione incrementale hardware.

### Quanti byte arrivano all'interfaccia di invio

[send-lengths.c](send-lengths.c) intercetta `sendmsg` dei due helper rigenerati e restituisce sempre `EAGAIN`. Li invoca separatamente, perché nel flusso reale il primo errore interrompe il percorso. [CSV](lengths.csv) identico su host e su ARM926. I valori sono byte richiesti, senza strutture di controllo, prima di qualsiasi trasferimento. Per ogni lunghezza arrotondata a 16 B il primo helper chiede 64 B in più, il secondo 16 B in più.

| Messaggio al transform | CBC richiesti | ECB richiesti |
| ---: | ---: | ---: |
| 68 | 144 | 96 |
| 65.616 | 65.680 | 65.632 |
| 98.384 | 98.448 | 98.400 |
| 131.072 | 131.136 | 131.088 |

Sul NAS `wmem_default` e `wmem_max` erano entrambi 180.224 B. Il valore predefinito equivale a 44 pagine da 4 KiB. [af_alg_sndbuf](https://github.com/gregkh/linux/blob/v6.12.119/include/crypto/if_alg.h#L187-L205) arrotonda `sk_sndbuf` alla pagina inferiore, con minimo una pagina, e detrae i byte accodati. È una stima a socket vuoto. La prova non misura `SO_SNDBUF` del singolo socket. Le due richieste usano socket operativi distinti. Nel [driver](https://github.com/gregkh/linux/blob/v6.12.119/drivers/crypto/marvell/cesa/cipher.c) la catena TDMA suddivide ulteriormente i trasferimenti. Con la [SRAM Kirkwood](https://github.com/gregkh/linux/blob/v6.12.119/arch/arm/boot/dts/marvell/kirkwood.dtsi#L255-L264) da 2.048 B e l'offset di 128 B il massimo per frammento è 1.920 B. Il conteggio degli invii non è un conteggio di IRQ o operazioni del motore.

### Disponibilità sul kernel 6.12.119

Le configurazioni ricostruite LCD Lab e LCD Net disabilitano `CONFIG_CRYPTO_CCM`, `CONFIG_CRYPTO_CTR` e `CONFIG_CRYPTO_USER_API_AEAD`. Entrambe abilitano `CONFIG_CRYPTO_DEV_MARVELL_CESA=m`. In `modules.dep` di entrambe le immagini sono presenti `af_alg`, `marvell-cesa` e `algif_skcipher`. Quest'ultimo è in `extra/revival` per Lab e in `kernel/crypto` per Net. Il preflight fisico conferma i tre moduli caricati e i due driver AES di tipo skcipher in `/proc/crypto`, senza provider CCM né modulo `algif_aead`. Lo stato di una [richiesta skcipher](https://github.com/gregkh/linux/blob/v6.12.119/crypto/algif_skcipher.c) è specifico della primitiva. [algif_aead](https://github.com/gregkh/linux/blob/v6.12.119/crypto/algif_aead.c#L85-L91), qui disabilitato, attende la fine degli invii con `MSG_MORE`. Non offre al chiamante un aggiornamento CCM per ciascun lotto tramite quel flag.

## S1 · verifica software

[ccm-api.c](ccm-api.c) usa soltanto l'[API CCM di Nettle](https://www.lysator.liu.se/~nisse/nettle/nettle.html#CCM) con lunghezze note, un contesto per operazione e un solo digest finale. Le chiamate intermedie sono multiple di 16 B. I [vettori 1 e 2 di RFC 3610](https://www.rfc-editor.org/rfc/rfc3610#section-8) verificano direttamente due risultati pubblici con tag da 8 B. La matrice sintetica usa invece i parametri SMB e puntatori disallineati. Per ogni taglia, le quattro uscite devono coincidere integralmente con GnuTLS. Poi il test apre una di queste uscite con l'API GnuTLS invariata e richiede il rifiuto di tag, AAD e, quando presente, testo cifrato alterati. La prova usa buffer di confronto interi. I 216 B misurati sono la sola dimensione del contesto Nettle.

| Esecuzione | TX coincidenti | RX accettati | RX alterati respinti |
| --- | ---: | ---: | ---: |
| [Host x86-64, ASan e UBSan](host.json) | 72 | 18 | 53 |
| [QEMU ARM926, librerie r4](arm.json) | 72 | 18 | 53 |

Per un buffer contiguo di 8.388.688 B servono 86, 65, 129 o 257 chiamate di cifratura rispettivamente a 96, 128, 64 o 32 KiB. Il caso da 128 KiB termina con 80 B. I confini degli iovec possono aumentare le chiamate. Il test esclude AF_ALG e l'integrazione nel worker. GnuTLS e Nettle condividono il backend software. I due risultati RFC forniscono il controllo esterno. Nessun dato di velocità è ricavato da QEMU.

## Riproduzione

Dalla directory corrente, con GCC e gli header di sviluppo di GnuTLS e Nettle disponibili, `bash verify.sh "$out"` esegue il test host in una directory nuova. Per ripetere anche la generazione e ARM impostare le variabili seguenti con percorsi assoluti. Usare un percorso di output senza spazi per `debugfs`. L'immagine locale resta aperta in sola lettura. Non pubblicare la directory prodotta che contiene librerie e sorgenti estratti.

```sh
sha256sum -c SHA256SUMS
export UPSTREAM_CIPHER="$gnutls_source/lib/nettle/cipher.c"
export R4_ROOT="$r4/candidate.ext4"
export ARM_CC="$toolchain/bin/arm-linux-gcc"
export QEMU_ARM="$qemu/bin/qemu-arm"
export HEADER_DIR="$headers/usr/include"
bash verify.sh "$out"
cmp arm.json "$out/arm.json"
cmp lengths.csv "$out/lengths.csv"
```

La prova ha usato GCC 15.2.0 su host, GCC 13.3.0 ARM EABI soft-float, QEMU 10.2.1, header Ubuntu `nettle-dev 3.10.2-1` e `libgnutls28-dev 3.8.12-2ubuntu1.1` per le API pubbliche comuni. I controlli dei digest dell'immagine, degli ELF e del sorgente sono in [verify.sh](verify.sh). [Manifesto dei test e dei risultati](SHA256SUMS).
