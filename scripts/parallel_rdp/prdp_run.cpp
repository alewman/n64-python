// SPDX-License-Identifier: MIT
// A headless driver for parallel-rdp (MIT, Copyright (c) 2020 Themaister), used as a
// detector by n64-python M4a: RDRAM image and command words in, RDRAM and TMEM out.
// usage: prdp_run rdram.bin commands.bin out_rdram.bin out_tmem.bin
// rdram.bin: big-endian bytes (8 MiB); commands.bin: big-endian 64-bit command words.
#include "context.hpp"
#include "device.hpp"
#include "rdp_device.hpp"
#include <cstdio>
#include <cstring>
#include <vector>
#include <stdexcept>

static std::vector<uint8_t> slurp(const char *path)
{
	FILE *f = fopen(path, "rb");
	if (!f) throw std::runtime_error(path);
	std::vector<uint8_t> data;
	uint8_t buf[65536];
	size_t n;
	while ((n = fread(buf, 1, sizeof(buf), f)) > 0) data.insert(data.end(), buf, buf + n);
	fclose(f);
	return data;
}

static unsigned length_of(unsigned op)
{
	if (op >= 0x08 && op <= 0x0f)
		return 4 + ((op & 4) ? 8 : 0) + ((op & 2) ? 8 : 0) + ((op & 1) ? 2 : 0);
	if (op == 0x24 || op == 0x25) return 2;
	return 1;
}

int main(int argc, char **argv)
{
	if (argc != 5) { fprintf(stderr, "usage\n"); return 2; }
	const size_t RDRAM = 8u << 20;
	auto rdram_in = slurp(argv[1]);
	auto cmds = slurp(argv[2]);
	rdram_in.resize(RDRAM);
	if (!Vulkan::Context::init_loader(nullptr)) { fprintf(stderr, "no loader\n"); return 3; }
	Vulkan::Context ctx;
	if (!ctx.init_instance_and_device(nullptr, 0, nullptr, 0)) { fprintf(stderr, "no device\n"); return 3; }
	Vulkan::Device dev;
	dev.set_context(ctx);
	RDP::CommandProcessor gpu(dev, nullptr, 0, RDRAM, RDRAM / 2,
	                          RDP::COMMAND_PROCESSOR_FLAG_HOST_VISIBLE_HIDDEN_RDRAM_BIT |
	                          RDP::COMMAND_PROCESSOR_FLAG_HOST_VISIBLE_TMEM_BIT);
	if (!gpu.device_is_supported()) { fprintf(stderr, "not supported\n"); return 3; }
	auto *ram = static_cast<uint8_t *>(gpu.begin_read_rdram());
	for (size_t i = 0; i < RDRAM; i++) ram[i ^ 3] = rdram_in[i];  // host words, little-endian
	gpu.end_write_rdram();
	std::vector<uint32_t> words;
	for (size_t i = 0; i + 8 <= cmds.size(); i += 8)
	{
		uint32_t hi = (cmds[i] << 24) | (cmds[i + 1] << 16) | (cmds[i + 2] << 8) | cmds[i + 3];
		uint32_t lo = (cmds[i + 4] << 24) | (cmds[i + 5] << 16) | (cmds[i + 6] << 8) | cmds[i + 7];
		words.push_back(hi);
		words.push_back(lo);
	}
	size_t at = 0;
	while (at < words.size())
	{
		unsigned n = 2 * length_of((words[at] >> 24) & 0x3f);
		if (at + n > words.size()) break;
		gpu.enqueue_command(n, &words[at]);
		at += n;
	}
	gpu.idle();
	ram = static_cast<uint8_t *>(gpu.begin_read_rdram());
	std::vector<uint8_t> out(RDRAM);
	for (size_t i = 0; i < RDRAM; i++) out[i] = ram[i ^ 3];
	FILE *f = fopen(argv[3], "wb"); fwrite(out.data(), 1, out.size(), f); fclose(f);
	auto *tmem = static_cast<uint8_t *>(gpu.get_tmem());
	std::vector<uint8_t> t(4096);
	// TMEM as 16-bit host elements (parallel-rdp shaders index elems[i ^ 1])
	for (size_t i = 0; i < 2048; i++) { uint16_t v; memcpy(&v, tmem + 2 * (i ^ 1), 2); t[2 * i] = v >> 8; t[2 * i + 1] = v & 0xff; }
	f = fopen(argv[4], "wb"); fwrite(t.data(), 1, t.size(), f); fclose(f);
	return 0;
}
