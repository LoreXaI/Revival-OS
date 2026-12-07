"""Generate a lab-only variant of the pinned GnuTLS Nettle backend."""
import argparse
import hashlib
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path, help="unmodified GnuTLS 3.8.13 lib/nettle/cipher.c")
parser.add_argument("destination", type=Path, help="lib/nettle/cipher.c in the private build copy")
parser.add_argument("--hardware-only", action="store_true")
parser.add_argument("--guard-contention", action="store_true", help="generate the queue-isolation experiment")
parser.add_argument("--optimized-ccm", action="store_true", help="use the profiled counter preparation and Nettle XOR")
parser.add_argument("--nettle-decrypt", action="store_true", help="compare Nettle XOR during authenticated opening")
args = parser.parse_args()
if args.nettle_decrypt and not args.optimized_ccm:
    parser.error("--nettle-decrypt requires --optimized-ccm")
if args.source.exists() and (args.source.resolve() == args.destination.resolve() or
                             (args.destination.exists() and args.source.samefile(args.destination))):
    parser.error("use a separate build copy")

upstream = args.source.read_bytes()
if hashlib.sha256(upstream).hexdigest() != "1fd1985ff09734f19b5846ebebc4d560f805536a96417b555abe479f075e0e8f":
    parser.error("unexpected GnuTLS 3.8.13 cipher.c digest")
source = upstream.decode()
fixture = (Path(__file__).resolve().parents[1] / "src/ccm-batch-fixture.c").read_text()

def replace(source, old, new):
    if source.count(old) != 1:
        raise ValueError("upstream anchor changed: " + old)
    return source.replace(old, new)

core = fixture[fixture.index("enum { BLOCK"):fixture.index("static void smb_aad")]
core = core[:core.index("static unsigned char plain")] + core[core.index("static int encrypt_blocks"):]
core = replace(core, "    int cbc;\n", """    int cbc;
    int fail;
    const struct aes128_ctx *fixture;
""")
core = replace(core, "static int encrypt_blocks(int transform, ", "static int encrypt_blocks(const struct cipher_pair *pair, ")
core = replace(core, "    int operation = accept4(transform, NULL, NULL, SOCK_CLOEXEC);", """    if (pair->fail == (cbc ? 2 : 1))
        return TRANSPORT_FAILURE;
    if (pair->fixture) {
        if (cbc) {
            unsigned char iv[16] = {0};
            cbc_aes128_encrypt(pair->fixture, iv, bytes, blocks, blocks);
        } else {
            aes128_encrypt(pair->fixture, bytes, blocks, blocks);
        }
        return 0;
    }
    int operation = accept4(cbc ? pair->cbc : pair->ecb, NULL, NULL, SOCK_CLOEXEC);""")
core = replace(core, "sendmsg(operation, &request, 0)", "sendmsg(operation, &request, MSG_DONTWAIT)")
core = replace(core, "    header->cmsg_level = SOL_ALG;\n    header->cmsg_type = ALG_SET_OP;", """    if (!header) {
        close(operation);
        return TRANSPORT_FAILURE;
    }
    header->cmsg_level = SOL_ALG;
    header->cmsg_type = ALG_SET_OP;""")
core = replace(core, "        header = CMSG_NXTHDR(&request, header);", """        header = CMSG_NXTHDR(&request, header);
        if (!header) {
            close(operation);
            return TRANSPORT_FAILURE;
        }""")
core = replace(core, "encrypt_blocks(pair->cbc,", "encrypt_blocks(pair,")
core = replace(core, "encrypt_blocks(pair->ecb,", "encrypt_blocks(pair,")
if args.optimized_ccm:
    core = replace(core, "static unsigned char stream[MAX_PAYLOAD + BLOCK];", """static uint32_t stream_words[(MAX_PAYLOAD + BLOCK) / sizeof(uint32_t)];
#define stream ((unsigned char *)stream_words)""")
    core = replace(core, """    for (size_t offset = 0; offset < padded; offset += BLOCK) {
        stream[offset] = 3;
        memcpy(stream + offset + 1, nonce, NONCE);
        put_u32(stream + offset + 1 + NONCE, offset / BLOCK);
    }""", """    unsigned char prefix[1 + NONCE] = {3};
    uint32_t words[3];
    memcpy(prefix + 1, nonce, NONCE);
    memcpy(words, prefix, sizeof(words));
    for (size_t counter = 0; counter < padded / BLOCK; counter++) {
        uint32_t *output = stream_words + 4 * counter;
        output[0] = words[0];
        output[1] = words[1];
        output[2] = words[2];
        put_u32((unsigned char *)(output + 3), counter);
    }""")
    core = replace(core, """        for (size_t i = 0; i < length; i++)
            output[i] = input[i] ^ stream[BLOCK + i];""",
                   "        memxor3(output, input, stream + BLOCK, length);")
    core = "#include <nettle/memxor.h>\n\n" + core
if args.nettle_decrypt:
    core = replace(core, """        for (size_t i = 0; i < length; i++)
            private_plain[i] = input[i] ^ stream[BLOCK + i];""",
                   "        memxor3(private_plain, input, stream + BLOCK, length);")
source = replace(source, "#include <intprops.h>\n", "#include <intprops.h>\n#include <linux/if_alg.h>\n#include <sys/socket.h>\n#include <unistd.h>\n#include <fcntl.h>\n#include <pthread.h>\n\n" + core)
source = replace(source, "\tsize_t rekey_counter;\n", """	size_t rekey_counter;
	struct cipher_pair ccm_lab_pair;
	int ccm_lab_mode;
	bool ccm_lab_trace;
""")
source = replace(source, "\tctx->enc = enc;\n", """	ctx->enc = enc;
	ctx->ccm_lab_pair.ecb = ctx->ccm_lab_pair.cbc = -1;
""")

helpers = r"""
static pthread_mutex_t ccm_lab_lock = PTHREAD_MUTEX_INITIALIZER;

static void ccm_lab_close(struct nettle_cipher_ctx *ctx)
{
    if (ctx->ccm_lab_pair.ecb >= 0)
        close(ctx->ccm_lab_pair.ecb);
    if (ctx->ccm_lab_pair.cbc >= 0)
        close(ctx->ccm_lab_pair.cbc);
    ctx->ccm_lab_pair = (struct cipher_pair){.ecb = -1, .cbc = -1};
    ctx->ccm_lab_mode = 0;
    ctx->ccm_lab_trace = false;
}

static void ccm_lab_trace(struct nettle_cipher_ctx *ctx, const char *event, size_t length)
{
    if (!ctx->ccm_lab_trace)
        return;
    int trace = open("/run/revival-ccm-lab.trace", O_WRONLY | O_APPEND | O_NOFOLLOW | O_CLOEXEC);
    if (trace < 0)
        return;
    dprintf(trace, "%s %zu\n", event, length);
    close(trace);
}

static int ccm_lab_keyed_socket(const char *name, const void *key)
{
    struct sockaddr_alg address = {.salg_family = AF_ALG, .salg_type = "skcipher"};
    memcpy(address.salg_name, name, strlen(name) + 1);
    int fd = socket(AF_ALG, SOCK_SEQPACKET | SOCK_CLOEXEC, 0);
    if (fd < 0)
        return -1;
    if (bind(fd, (const struct sockaddr *)&address, sizeof(address)) < 0 ||
        setsockopt(fd, SOL_ALG, ALG_SET_KEY, key, BLOCK) < 0) {
        close(fd);
        return -1;
    }
    return fd;
}

static void ccm_lab_setkey(struct nettle_cipher_ctx *ctx, const void *key)
{
    const char *mode = secure_getenv("REVIVAL_CCM_LAB");
    if (!mode || _gnutls_fips_mode_enabled())
        return;
    ctx->ccm_lab_trace = secure_getenv("REVIVAL_CCM_TRACE") != NULL;
    if (!strcmp(mode, "fixture") || !strcmp(mode, "fault")) {
        ctx->ccm_lab_mode = !strcmp(mode, "fault") ? 2 : 1;
        ctx->ccm_lab_pair.fixture = ctx->ctx_ptr;
    } else if (!strcmp(mode, "afalg")) {
        ctx->ccm_lab_mode = 3;
        ctx->ccm_lab_pair.ecb = ccm_lab_keyed_socket("mv-ecb-aes", key);
        if (ctx->ccm_lab_pair.ecb >= 0)
            ctx->ccm_lab_pair.cbc = ccm_lab_keyed_socket("mv-cbc-aes", key);
        if (ctx->ccm_lab_pair.cbc < 0) {
            ccm_lab_trace(ctx, "missing-driver", 0);
            ccm_lab_close(ctx);
        }
    }
}

static bool ccm_lab_shape(struct nettle_cipher_ctx *ctx, const void *nonce,
                          size_t nonce_size, const void *aad, size_t aad_size,
                          size_t tag_size, size_t length)
{
    if (!ctx->ccm_lab_mode)
        return false;
    if (nonce_size != NONCE || aad_size != AAD || tag_size != BLOCK ||
        length > MAX_PAYLOAD || !nonce || !aad) {
        ccm_lab_trace(ctx, "shape-fallback", length);
        return false;
    }
    return true;
}
"""
helper_anchor = "static int wrap_nettle_cipher_setkey("
source = replace(source, helper_anchor, helpers + "\n" + helper_anchor)
anchor = "\tif (ctx->cipher->key_size > 0 &&\n"
source = replace(source, anchor, "\tccm_lab_close(ctx);\n\n" + anchor)
key_anchor = "\t\tctx->cipher->set_decrypt_key(ctx->ctx_ptr, key);\n"
source = replace(source, key_anchor, key_anchor + """
	if (ctx->cipher->algo == GNUTLS_CIPHER_AES_128_CCM)
		ccm_lab_setkey(ctx, key);
""")
close_anchor = "\tzeroize_key(ctx->ctx_ptr, ctx->cipher->ctx_size);\n"
source = replace(source, close_anchor, "\tccm_lab_close(ctx);\n" + close_anchor)
encrypt_anchor = "\t\tctx->cipher->aead_encrypt(ctx, nonce_size, nonce, auth_size,\n"
source = replace(source, encrypt_anchor, """		if (ccm_lab_shape(ctx, nonce, nonce_size, auth, auth_size, tag_size, plain_size) &&
		    encr_size >= plain_size + tag_size && !pthread_mutex_lock(&ccm_lab_lock)) {
			struct cipher_pair pair = ctx->ccm_lab_pair;
			if (ctx->ccm_lab_mode == 2)
				pair.fail = 1;
			int status = seal(&pair, nonce, auth, plain, plain_size, encr);
			pthread_mutex_unlock(&ccm_lab_lock);
			if (!status) {
				ccm_lab_trace(ctx, "encrypt", plain_size);
				return 0;
			}
			ccm_lab_trace(ctx, "encrypt-transport-fallback", plain_size);
		}

""" + encrypt_anchor)
decrypt_anchor = "\t\tret = ctx->cipher->aead_decrypt(ctx, nonce_size, nonce,\n"
prefix, boundary, target = source.partition("static int wrap_nettle_cipher_aead_decrypt(")
assert boundary
source = prefix + boundary + replace(target, decrypt_anchor, """		if (ccm_lab_shape(ctx, nonce, nonce_size, auth, auth_size, tag_size, encr_size) &&
		    !pthread_mutex_lock(&ccm_lab_lock)) {
			struct cipher_pair pair = ctx->ccm_lab_pair;
			if (ctx->ccm_lab_mode == 2)
				pair.fail = 2;
			int status = open_and_verify(&pair, nonce, auth, encr, encr_size, plain);
			bool software_replay = status == TRANSPORT_FAILURE;
			if (software_replay) {
				ccm_lab_trace(ctx, "decrypt-transport-fallback", encr_size);
				status = ctx->cipher->aead_decrypt(ctx, nonce_size, nonce, auth_size,
				                                 auth, tag_size, encr_size, private_plain, encr)
					? 0 : AUTHENTICATION_FAILURE;
				if (!status)
					memcpy(plain, private_plain, encr_size);
				gnutls_memset(private_plain, 0, encr_size);
			}
			pthread_mutex_unlock(&ccm_lab_lock);
			if (status) {
				ccm_lab_trace(ctx, "auth-rejected", encr_size);
				return gnutls_assert_val(GNUTLS_E_DECRYPTION_FAILED);
			}
			if (!software_replay)
				ccm_lab_trace(ctx, "decrypt", encr_size);
			return 0;
		}

""" + decrypt_anchor)
if args.guard_contention:
    source = replace(source, "    int fail;\n", "    int fail;\n    int hold;\n")
    source = replace(source, """    if (pair->fail == (cbc ? 2 : 1))
        return TRANSPORT_FAILURE;
""", """    if (pair->fail == (cbc ? 2 : 1)) {
        /* Model a short receive that changed one scratch block. */
        aes128_encrypt(pair->fixture, BLOCK, blocks, blocks);
        return TRANSPORT_FAILURE;
    }
    if (pair->hold && cbc) {
        /* Only the offline two-thread fixture supplies these descriptors. */
        char release;
        if (write(56, "H", 1) != 1 || read(57, &release, 1) != 1 || release != 'G')
            return TRANSPORT_FAILURE;
    }
""")
    source = replace(source, '    if (!strcmp(mode, "fixture") || !strcmp(mode, "fault")) {',
                     '    if (!strcmp(mode, "fixture") || !strcmp(mode, "fault") || !strcmp(mode, "hold")) {')
    source = replace(source, "        ctx->ccm_lab_pair.fixture = ctx->ctx_ptr;\n",
                     '        ctx->ccm_lab_pair.fixture = ctx->ctx_ptr;\n        ctx->ccm_lab_pair.hold = !strcmp(mode, "hold");\n')
    anchor = "static int ccm_lab_keyed_socket("
    source = replace(source, anchor, """static bool ccm_lab_trylock(struct nettle_cipher_ctx *ctx, const char *busy_event, size_t length)
{
    if (!pthread_mutex_trylock(&ccm_lab_lock))
        return true;
    ccm_lab_trace(ctx, busy_event, length);
    return false;
}

""" + anchor)
    source = replace(source, """		if (ccm_lab_shape(ctx, nonce, nonce_size, auth, auth_size, tag_size, plain_size) &&
		    encr_size >= plain_size + tag_size && !pthread_mutex_lock(&ccm_lab_lock)) {
""", """		if (ccm_lab_shape(ctx, nonce, nonce_size, auth, auth_size, tag_size, plain_size) &&
		    encr_size >= plain_size + tag_size &&
		    ccm_lab_trylock(ctx, "encrypt-busy-fallback", plain_size)) {
""")
    anchor = "static int wrap_nettle_cipher_aead_decrypt("
    source = replace(source, anchor, """static int ccm_lab_replay_open(struct nettle_cipher_ctx *ctx, const void *nonce,
                               const void *auth, const void *input, size_t length,
                               void *scratch, void *output)
{
    int ok = ctx->cipher->aead_decrypt(ctx, NONCE, nonce, AAD, auth, BLOCK,
                                      length, scratch, input);
    if (ok)
        memcpy(output, scratch, length);
    gnutls_memset(scratch, 0, length);
    return ok ? 0 : AUTHENTICATION_FAILURE;
}

""" + anchor)
    source = replace(source, """		if (ccm_lab_shape(ctx, nonce, nonce_size, auth, auth_size, tag_size, encr_size) &&
		    !pthread_mutex_lock(&ccm_lab_lock)) {
""", """		if (ccm_lab_shape(ctx, nonce, nonce_size, auth, auth_size, tag_size, encr_size)) {
			if (!ccm_lab_trylock(ctx, "decrypt-busy-fallback", encr_size)) {
				void *scratch = gnutls_malloc(encr_size ? encr_size : 1);
				if (!scratch)
					return gnutls_assert_val(GNUTLS_E_MEMORY_ERROR);
				int status = ccm_lab_replay_open(ctx, nonce, auth, encr, encr_size, scratch, plain);
				gnutls_free(scratch);
				if (status) {
					ccm_lab_trace(ctx, "auth-rejected", encr_size);
					return gnutls_assert_val(GNUTLS_E_DECRYPTION_FAILED);
				}
				return 0;
			}
""")
    source = replace(source, """				status = ctx->cipher->aead_decrypt(ctx, nonce_size, nonce, auth_size,
				                                 auth, tag_size, encr_size, private_plain, encr)
					? 0 : AUTHENTICATION_FAILURE;
				if (!status)
					memcpy(plain, private_plain, encr_size);
				gnutls_memset(private_plain, 0, encr_size);
""", """				status = ccm_lab_replay_open(ctx, nonce, auth, encr, encr_size, private_plain, plain);
""")
if args.hardware_only:
    start = source.index("    if (pair->fail == ")
    end = source.index("    int operation = accept4(", start)
    source = source[:start] + source[end:]
    source = source.replace("    int fail;\n", "").replace("    const struct aes128_ctx *fixture;\n", "")
    if args.guard_contention:
        source = replace(source, "    int hold;\n", "")
    start = source.index('    if (!strcmp(mode, "fixture")')
    end = source.index('if (!strcmp(mode, "afalg"))', start)
    source = source[:start] + "    " + source[end:]
    for stage in (1, 2):
        source = replace(source, f"\t\t\tif (ctx->ccm_lab_mode == 2)\n\t\t\t\tpair.fail = {stage};\n", "")
args.destination.write_text(source)
