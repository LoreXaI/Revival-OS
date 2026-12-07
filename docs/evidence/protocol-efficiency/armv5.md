# Audit delle implementazioni scalari ARMv5

L'audit usa la root RC25 associata allo SHA-256 `180c135901021e5848d1d0a953a2bca73971012cbdd599741244b203b75d83a5`. Sono stati estratti soltanto gli ELF necessari. Configurazioni, simboli, disassemblaggio e tracce d'esecuzione sono stati verificati con il profilo ARM926. Le nuove misure isolate in RAM distinguono l'emulazione dal Feroceon. Gli SHA-256 di Nettle, OpenSSL e glibc sul NAS coincidevano con quelli degli ELF estratti dalla root documentata. [Identità della RC25](../v1.0-rc25/reference-digests.json) · [Registro dei collaudi](../v1.0-rc25/README.md)

## Implementazioni individuate

| Percorso | Implementazione nella RC25 | Evidenza |
| --- | --- | --- |
| Samba 4.22.11, firma CMAC e GMAC | GnuTLS privata 3.8.13 con Nettle 3.10.1. AES, CMAC e GHASH in C sul percorso firma. | La Nettle della root coincide byte per byte con la build Buildroot. La ricetta ARMv5 disabilita l'assembler e NEON. Traccia ARM926 di `_nettle_ghash_update`. [Ricetta Nettle fissata](https://github.com/buildroot/buildroot/blob/2025.02.20/package/nettle/nettle.mk) |
| Samba cifrato, CCM | GnuTLS privata con il percorso CCM CESA già qualificato e ripiego software Nettle. | ELF e dipendenze della libreria privata riscontrati nella root. Prova fisica AES-CCM concorrente con recheck rTorrent. [Integrazione Samba](../../../cesa/README.md) · [Prova fisica RC25](../v1.0-rc25/README.md#cesa-and-application-crypto) |
| HTTPS, Lighttpd 1.4.81 | `mod_openssl.so` carica OpenSSL 3.5.9. La build corrispondente all'ELF esclude gli engine AF_ALG e devcrypto. | L'ELF della root coincide con la build OpenSSL dopo strip. Le primitive richiamate direttamente in ARM926 eseguono `_armv4_AES_encrypt`, `ChaCha20_ctr32`, `poly1305_blocks`, `poly1305_emit` e `gcm_ghash_4bit`. [ChaCha20](https://github.com/openssl/openssl/blob/openssl-3.5.9/crypto/chacha/asm/chacha-armv4.pl) · [Poly1305](https://github.com/openssl/openssl/blob/openssl-3.5.9/crypto/poly1305/asm/poly1305-armv4.pl) · [AES](https://github.com/openssl/openssl/blob/openssl-3.5.9/crypto/aes/asm/aes-armv4.pl) · [GHASH](https://github.com/openssl/openssl/blob/openssl-3.5.9/crypto/modes/asm/ghash-armv4.pl) |
| SFTP dati, OpenSSH 10.6p2 | ChaCha20 e Poly1305 interni anche a `sshd-session`. AES-CTR usa le routine interne Rijndael. | `sshd` e `sshd-session` coincidono con la build senza `WITH_OPENSSL` dopo strip. Nel binario con simboli compaiono `chacha_encrypt_bytes`, `poly1305_auth`, `aesctr_encrypt_bytes` e `rijndaelEncrypt`. [Ricetta Revival](../../../buildroot/package/revival-sftp/revival-sftp.mk) |
| SSH amministrativo, Dropbear 2026.93 | Crittografia di trasporto incorporata con LibTomCrypt. | Il binario coincide con la build di Dropbear archiviata. L'SFTP effettuato tramite il sottosistema di questo listener eredita la crittografia del trasporto Dropbear. Il collaudo OpenSSH dati è distinto. [Accesso remoto](../../../buildroot/full-system/remote-access/README.md) |
| `memcpy` | glibc 2.39 usa già assembler ARM scalare con copie a registri multipli e prefetch. | Simbolo `memcpy@GLIBC_2.4`, disassemblaggio dell'ELF e traccia ARM926. [glibc 2.39](https://github.com/bminor/glibc/blob/glibc-2.39/sysdeps/arm/memcpy.S) |
| `memxor` | Nettle 3.10.1 usa il percorso C. | Il disassemblaggio mostra gestione di parole allineate e code per byte. GHASH richiama `nettle_memxor` per blocchi da 16 byte. [Sorgenti Nettle](https://ftp.gnu.org/gnu/nettle/) |

Gli ELF riportano `Tag_CPU_arch: v5TEJ`. I simboli locali dell'OpenSSL archiviata sono stati correlati agli indirizzi virtuali delle istruzioni tracciate, ricavati dalle mappature del processo ARM. La traccia dimostra la selezione delle primitive richiamate dal microbenchmark. L'identificazione del consumatore TLS usa le dipendenze ELF e la configurazione di Lighttpd.

## Misure isolate in RAM

QEMU user-mode ARM926 con loader e librerie della root RC25, richieste da 4, 16 e 64 KiB, coppie di offset sorgente/destinazione 0/0 e 1/3, tre repliche per cella in ordine pseudocasuale ripetibile. Ogni replica elabora 2 MiB di dati sintetici dopo una richiesta di riscaldamento. La prova in concorrenza esegue tre coppie GMAC e ChaCha20 in processi separati. Sono passati **222 confronti di digest**, inclusi sei in concorrenza, e **36 confronti aggiuntivi byte per byte**. Il riferimento usa `cryptography` 46.0.5 sul PC e formule elementari per le copie e XOR. Per i casi OpenSSL si tratta di una build di riferimento separata della stessa famiglia. Queste cifre misurano il tempo CPU del processo emulato, inclusa la traduzione. I due buffer sintetici occupano circa 128 KiB complessivi, oltre alle strutture delle librerie. La misura del consumo CPU totale, della memoria residente e della contesa sul Feroceon appartiene al collaudo fisico.

| Operazione | Provider | CPU emulatore, ns/byte a 4 KiB | CPU emulatore, ns/byte a 64 KiB | CPU emulatore, ns/byte a 64 KiB, offset 1/3 |
| --- | --- | ---: | ---: | ---: |
| AES-128 ECB | Nettle / OpenSSL | 10,978 / 14,015 | 10,687 / 12,482 | 10,894 / 12,580 |
| AES-128 CMAC | Nettle / OpenSSL | 16,388 / 16,007 | 16,468 / 13,300 | 18,406 / 15,012 |
| AES-128 GMAC | Nettle / OpenSSL | 54,490 / 12,843 | 56,915 / 10,982 | 57,454 / 11,013 |
| AES-128 CCM | Nettle C | 28,632 | 27,198 | 28,612 |
| ChaCha20 | Nettle / OpenSSL | 7,681 / 4,830 | 7,372 / 3,234 | 8,105 / 3,853 |
| Poly1305 | OpenSSL | 3,232 | 3,073 | 3,064 |
| `memcpy` | glibc | 0,178 | 0,166 | 0,218 |
| `memxor` con inizializzazione del buffer | Nettle C | 0,720 | 0,674 | 0,716 |

Le celle allineate sono mediane 0/0. GMAC misura autenticazione di soli dati associati, inclusi inizializzazione per richiesta e tag, e rappresenta il costo di GHASH nel relativo contesto. Nel banco Samba RC25 già archiviato, a 64 KiB emulati l'aggiornamento GHASH di Nettle richiedeva 60,89 ms/MiB di CPU processo e il GMAC diretto Nettle 60,69 ms/MiB, su lotti separati. La firma GMAC applicativa Samba nello stesso dossier richiedeva 60,54 ms/MiB. L'esecuzione del codice scalare OpenSSL a 4 bit è confermata, ma usa accessi di tabella indicizzati dallo stato intermedio. Nettle ha adottato scansione della tabella con sequenza fissa e maschere per preservare le proprietà contro i canali laterali. Il divario emulato confronta questi due percorsi e l'adozione del percorso 4 bit per Samba è esclusa. [Sorgenti e note di rilascio Nettle](https://ftp.gnu.org/gnu/nettle/) · [Sorgente GHASH OpenSSL verificato](https://github.com/openssl/openssl/blob/openssl-3.5.9/crypto/modes/asm/ghash-armv4.pl)

### Microprova dell'assembler Nettle per `memxor`

È stato compilato il solo `arm/memxor.asm` di Nettle 3.10.1 per ARMv5TE. Il simbolo è stato interposto esclusivamente nei processi QEMU della prova. Traccia ARM926 del simbolo caricato anche durante GMAC. Sono passate **80 misure con digest indipendente** e **208 verifiche ai bordi**, con lunghezze 1–129 byte e tutte le combinazioni di offset 0–3 per le lunghezze provate. Su 16 e 64 KiB la prova isolata delle copie XOR mostra un rapporto di costo C/assembler tra 1,06× e 1,20×. Sul GMAC il rapporto resta tra 0,999× e 1,019×. L'assembler per le copie XOR rimane differito. Per riaprirlo serve un profilo fisico che individui un costo rilevante delle copie nell'applicazione.

## Misure isolate sul Feroceon

Sul TS-419P+ sono passati **96 confronti con il digest di riferimento**, con 12 percorsi, messaggi da 16 e 64 KiB, offset sorgente/destinazione 0/0 e 1/3 e due repliche in ordine pseudocasuale ripetibile. Il microbenchmark usa i due buffer in RAM già descritti e misura 8 MiB elaborati per replica, oppure 64 MiB per copia e XOR. Nella tabella, le coppie indicano Nettle e OpenSSL nello stesso ordine.

| Operazione | CPU processo, ns/byte a 16 KiB | CPU processo, ns/byte a 64 KiB | CPU processo, ns/byte a 64 KiB, offset 1/3 |
| --- | ---: | ---: | ---: |
| AES-128 ECB | 51,96 / 43,25 | 52,52 / 42,19 | 52,27 / 42,39 |
| AES-128 CMAC | 61,68 / 45,29 | 62,17 / 44,14 | 65,56 / 48,06 |
| AES-128 GMAC | 146,36 / 37,16 | 145,95 / 36,12 | 147,66 / 36,09 |
| AES-128 CCM, Nettle | 116,53 | 117,65 | 120,10 |
| ChaCha20 | 24,03 / 16,67 | 24,61 / 16,20 | 26,33 / 22,53 |
| Poly1305, OpenSSL | 4,46 | 4,81 | 4,77 |
| `memcpy`, glibc | 0,48 | 0,60 | 1,17 |
| `memxor` con inizializzazione, Nettle | 2,49 | 3,20 | 3,71 |

A 64 KiB allineati OpenSSL ha elaborato 56,87 MiB/s con ChaCha20 e 25,40 MiB/s con GMAC. Sono velocità del microbenchmark con buffer riutilizzati. Il delta CPU totale letto da SSH include le sessioni di controllo e i servizi in esecuzione. Per esempio, le mediane grezze per GMAC sono 244,38 ms/MiB con Nettle e 91,25 con OpenSSL. Per attribuire il costo della singola primitiva la tabella usa il clock CPU del processo misurato all'interno del ciclo. La differenza fra i due GMAC è confermata sul silicio e conserva il limite di sicurezza della comparazione. I risultati end-to-end usano finestre di misura distinte. [Samba](samba.md) · [SFTP e HTTPS](sftp-https.md)

## Riferimenti fisici e decisioni

La qualifica fisica esistente delle primitive AES usa tre repliche per modalità, provider e dimensione. Per AES-CBC a 4 KiB, AF_ALG con `mv-cbc-aes` ha raggiunto 24,14 MiB/s e 19,45 ms/MiB di CPU processo. OpenSSL software ha raggiunto 20,94 MiB/s e 46,67 ms/MiB. A 256 byte il software ha raggiunto 18,13 MiB/s, rispetto a 3,54 MiB/s di AF_ALG. Per l'interpretazione i tempi di processo lasciano fuori il costo complessivo di kernel e interrupt. Queste misure di primitive in RAM sono distinte dai risultati SMB, HTTPS e SSH sul dispositivo. [Riepilogo dei collaudi RC25](../v1.0-rc25/README.md#cesa-and-application-crypto) · [Tabella delle misure fisiche](../../../wiki/docs/testing/performance.md)

| Candidato | Decisione e motivazione |
| --- | --- |
| OpenSSL scalare già compilato | **Conservare** per HTTPS. I generatori OpenSSL a licenza Apache-2.0 includono già i percorsi scalari effettivamente tracciati. Registrare la suite negoziata e misurare trasferimenti sostenuti da RAID. [Licenza OpenSSL](https://openssl-library.org/source/license/) · [Origine CRYPTOGAMS e licenza del repository](https://github.com/dot-asm/cryptogams/blob/master/LICENSE) |
| Nettle scalare e Samba | **Conservare** GMAC software con accessi a tabella a sequenza fissa, preferenza CMAC e CCM con il backend qualificato. Il ramo ARMv5 del pacchetto evita di attivare globalmente assembler con vincoli ISA differenti. Nettle 4.0 conserva lo stesso ciclo generico GHASH, riduce lo spazio dichiarato per la tabella in ciascun contesto e cambia SONAME. Differire l'aggiornamento per questa specifica ottimizzazione. [Ricetta e licenza Nettle](https://github.com/buildroot/buildroot/blob/2025.02.20/package/nettle/nettle.mk) · [Archivio Nettle 4.0](https://ftp.gnu.org/gnu/nettle/nettle-4.0.tar.gz) |
| ChaCha scalare Linux | **Escludere** il trapianto in userspace. Il sorgente kernel è GPL-2.0 e implementa l'ABI interna del kernel. OpenSSL offre già il percorso scalare adatto per TLS. L'uso di un'API kernel da userspace richiederebbe misure del costo per richiesta e una ragione applicativa. [Linux 6.12](https://github.com/torvalds/linux/blob/v6.12/arch/arm/crypto/chacha-scalar-core.S) |
| BearSSL | **Differire** come comparatore di GHASH o Poly1305 a tempo costante. Verificare anche la latenza delle istruzioni di moltiplicazione sulla specifica CPU. La priorità resta una correzione upstream nei provider in uso, in presenza di un beneficio fisico e una revisione delle proprietà di sicurezza. [Supporto BearSSL](https://bearssl.org/support.html) · [Primitive a tempo costante](https://www.bearssl.org/constanttime.html) |
| `memcpy` e `memxor` | **Conservare** `memcpy` ARM di glibc e differire la variante `memxor` selettiva. La prima misura da aggiungere sul silicio è l'attribuzione di CPU alle copie e alle primitive durante una sessione reale. [glibc ARM](https://github.com/bminor/glibc/blob/glibc-2.39/sysdeps/arm/memcpy.S) |
| OpenSSH dati | **Conservare** i percorsi incorporati e misurare prima il servizio reale. Il risultato OpenSSL scalare di HTTPS o il precedente Dropbear su file in RAM hanno perimetri distinti. [Servizio dati OpenSSH](../../../buildroot/full-system/remote-access/README.md) |

Per valutare una variante futura, misurare anche le richieste da 4 KiB e la concorrenza sul Feroceon nelle stesse condizioni del controllo. Prima di attribuire un beneficio al protocollo, ripetere il confronto con il client e la configurazione effettivi. Le eventuali adozioni devono preservare il modello di sicurezza, la verifica dei tag e la compatibilità ARMv5TE.
