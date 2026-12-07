#ifndef REVIVAL_AMULE_AICH_LEAF_H
#define REVIVAL_AMULE_AICH_LEAF_H

#include <cstdio>
#include <cstdlib>
#include <cstring>

#include "revival-cesa-transport.h"

// One transform per hashing thread, one operation per contiguous AICH leaf.
// rTorrent supplies the same explicit-driver open/accept/send/receive primitives.
class RevivalAichProvider {
public:
	~RevivalAichProvider() { disable(); }
	RevivalAichProvider() = default;
	RevivalAichProvider(const RevivalAichProvider&) = delete;
	RevivalAichProvider& operator=(const RevivalAichProvider&) = delete;

	enum class Result { Software, Hardware, Fallback };

	Result digest(const uint8_t *input, uint32 length, CAICHHash &result)
	{
		if (!requested || length < 65536) return Result::Software;
		if (!opened) {
			opened = true;
			transform = revival_cesa_open();
			if (transform >= 0) {
				// Full AICH leaf, same final-send path and length as the bulk workload.
				static const uint8_t expected[SHA1_BYTES] = {
					0xfe, 0xd8, 0x7d, 0x14, 0x72, 0x4a, 0x62, 0x91, 0xbc, 0x5c,
					0x2d, 0xea, 0x8d, 0x05, 0x94, 0xab, 0x4d, 0xfb, 0xd3, 0xe6};
				uint8_t observed[SHA1_BYTES];
				auto *zeros = static_cast<uint8_t *>(std::calloc(EMBLOCKSIZE, 1));
				const bool ok = zeros && operation(zeros, EMBLOCKSIZE, observed) &&
					!std::memcmp(expected, observed, sizeof(expected));
				std::free(zeros);
				if (!ok) disable();
				if (stats()) std::fprintf(stderr, "revival-aich KAT=%s driver=mv-sha1\n", ok ? "pass" : "fail");
			}
		}
		if (transform < 0) return Result::Fallback;
		uint8_t observed[SHA1_BYTES];
		if (!operation(input, length, observed)) {
			disable();
			return Result::Fallback;
		}
		result.Read(observed);
		return Result::Hardware;
	}

	void disable()
	{
		if (transform >= 0) close(transform);
		transform = -1;
	}

	static bool stats()
	{
		static const bool enabled = setting("REVIVAL_AMULE_AICH_STATS", "1");
		return enabled;
	}

private:
	static bool setting(const char *name, const char *match)
	{
		const char *v = std::getenv(name);
		return v && !std::strcmp(v, match);
	}

	bool operation(const uint8_t *input, uint32 length, uint8_t digest[SHA1_BYTES]) const
	{
		int fd = revival_cesa_accept(transform);
		if (fd < 0) return false;
		const bool ok = af_alg_sha1_send(fd, input, length, 0) == 0 &&
			af_alg_sha1_receive(fd, digest) == 0;
		close(fd);
		return ok;
	}

	const bool requested = !setting("REVIVAL_AMULE_AICH_CESA", "0");
	bool opened = false;
	int transform = -1;
};

static void RevivalHashAichPart(const uint8_t *input, uint32 length, CAICHHashTree &tree)
{
	static thread_local RevivalAichProvider provider;
	CScopedPtr<CAICHHashAlgo> software(CAICHHashSet::GetNewHashAlgo());
	unsigned hardware = 0, fallback = 0, small = 0, verified = 0, mismatches = 0;
	for (uint32 offset = 0; offset < length; offset += EMBLOCKSIZE) {
		const uint32 count = std::min<uint32>(EMBLOCKSIZE, length - offset);
		CAICHHash hash;
		auto mode = provider.digest(input + offset, count, hash);
		// New AICH roots lack a prior expected value. Check the first hardware
		// leaf of every part against the immutable source before inserting it.
		if (mode != RevivalAichProvider::Result::Hardware || !verified) {
			CAICHHash reference;
			software->Reset();
			software->Add(input + offset, count);
			software->Finish(reference);
			if (mode == RevivalAichProvider::Result::Hardware) {
				++verified;
				if (hash != reference) {
					provider.disable();
					mode = RevivalAichProvider::Result::Fallback;
					++mismatches;
				}
			}
			hash = reference;
		}
		hardware += mode == RevivalAichProvider::Result::Hardware;
		fallback += mode == RevivalAichProvider::Result::Fallback;
		small += count < 65536;
		tree.SetBlockHash(count, offset, software.get(), &hash);
	}
	tree.ReCalculateHash(software.get(), false);
	if (RevivalAichProvider::stats())
		std::fprintf(stderr, "revival-aich part=%u hw=%u fallback=%u small=%u checked=%u mismatches=%u\n",
			length, hardware, fallback, small, verified, mismatches);
}

#endif
