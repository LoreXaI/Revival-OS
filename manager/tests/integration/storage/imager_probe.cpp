// SPDX-License-Identifier: GPL-3.0-or-later
// Optional integration probe. Link only the upstream temporary-file backend.
#include "privileged_io/backends/in_process_test.h"
#include <array>
#include <filesystem>
#include <iostream>

int main() {
    using namespace rpi_imager::privileged;
    namespace fs = std::filesystem;
    const auto work = fs::current_path() / "scratch";
    if (!fs::create_directory(work)) return 1;
    const auto output = work / "synthetic.img";
    std::array<std::byte, 4096> data{}, readback{};
    data.fill(std::byte{42});
    backends::InProcessTestBackend::Options opts;
    opts.device_bytes = data.size();
    opts.device_file_path = output.string();
    backends::InProcessTestBackend backend(opts);
    auto session = backend.openSession("", {});
    if (!session.ok) return 2;
    auto written = backend.writeChunk(session.value, 0, data.data(), data.size());
    if (!written.ok || written.value != data.size() || !backend.syncDevice(session.value).ok) return 3;
    auto read = backend.readChunk(session.value, 0, readback.data(), readback.size());
    if (!read.ok || read.value != data.size() || readback != data) return 4;
    if (!backend.closeSession(session.value).ok) return 5;
    std::cout << output << '\n';
}
