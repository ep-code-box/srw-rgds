/* SPDX-License-Identifier: GPL-3.0-or-later
 * Unpacks a PS Vita game package with the licence of the person who bought it.
 *
 *   vitaunpack <game.pkg or update.pkg> <licence> <new folder>
 *
 * licence: work.bin or <content id>.rif (512 bytes), or a text file holding its zRIF form.
 * An update is opened with the game's own licence and holds only the files it changes; the caller lays them over the game's.
 * Writes <folder>/app (the game's files, readable), <folder>/eboot.bin and <folder>/libc.suprx (the programs, not encrypted).
 *
 * The package layout is as in Vita3K's pkg.cpp (after mmozeiko's pkg2zip); the file system layer, the program layer and
 * every key come from Vita3K's and psvpfstools' sources, which build.sh fetches. None of them are in this repository.
 */
#include <F00DKeyEncryptorFactory.h>
#include <PsvPfsParserConfig.h>
#include <openssl/evp.h>
#include <packages/license.h>
#include <packages/pkg.h>
#include <packages/sce_types.h>
#include <rif2zrif.h>
#include <util/bytes.h>
#include <util/string_utils.h>
#include <b64/cdecode.h>
#include <zRIF/keyflate.h>

#include <iostream>
#include <streambuf>
#include <sys/wait.h>
#include <unistd.h>

// The two helpers sce_utils.cpp takes from parts of Vita3K that need SDL and a newer C++ library than the Mac's.
std::vector<uint8_t> string_utils::string_to_byte_array(std::string_view s) {
    std::vector<uint8_t> out;
    for (size_t i = 0; i + 1 < s.size(); i += 2) out.push_back(uint8_t(std::stoul(std::string(s.substr(i, 2)), nullptr, 16)));
    return out;
}
std::string fs_utils::path_to_utf8(const fs::path &p) { return p.string(); }

[[noreturn]] static void die(const std::string &why) { throw std::runtime_error(why); }

// The libraries narrate on standard output, the licence's own key text included: none of that is shown. What they say of
// each file they have done moves the count of the work.
struct Quiet : std::streambuf {
    std::string line; fs::path root; uint64_t done = 0, all = 0; int shown = -1; std::streambuf *before;
    explicit Quiet(const fs::path &r) : root(r) {
        std::error_code bad;
        for (const auto &e : fs::recursive_directory_iterator(root, bad)) if (e.is_regular_file(bad)) all += e.file_size(bad);
        before = std::cout.rdbuf(this);
    }
    ~Quiet() { std::cout.rdbuf(before); }
    int overflow(int c) override {
        if (c != '\n') { if (c != EOF && line.size() < 4096) line += char(c); return 0; }
        if (line.starts_with("Decrypted: ") || line.starts_with("Copied: ")) {
            std::string n = line.substr(line.find(": ") + 2);
            if (n.size() > 1 && n.front() == '"') n = n.substr(1, n.size() - 2);
            std::error_code bad; const uint64_t size = fs::file_size(n, bad);
            if (!bad) done += size;
            if (const int now = all ? int(std::min<uint64_t>(done * 100 / all, 100)) : 0; now != shown) { shown = now; std::cerr << "decrypting " << now << "%\n"; }
        }
        line.clear(); return 0;
    }
};

struct Ctr { // AES-128-CTR over the package's data area, from any 16-byte step
    EVP_CIPHER_CTX *c = EVP_CIPHER_CTX_new();
    uint8_t key[16], iv[16];
    ~Ctr() { EVP_CIPHER_CTX_free(c); }
    void at(uint64_t offset) {
        if (offset % 16) die("a part of the package does not start on a 16-byte step");
        uint8_t n[16]; uint64_t add = offset / 16;
        for (int i = 15; i >= 0; i--) { add += iv[i]; n[i] = uint8_t(add); add >>= 8; }
        if (EVP_DecryptInit_ex(c, EVP_aes_128_ctr(), nullptr, key, n) != 1) die("AES failed");
    }
    void run(uint8_t *p, size_t size) { int out = 0; if (EVP_DecryptUpdate(c, p, &out, p, int(size)) != 1 || size_t(out) != size) die("AES failed"); }
};

struct Package {
    std::ifstream f; uint64_t size; PkgHeader h{}; PkgExtHeader x{}; Ctr aes; uint64_t data, items = 0; uint32_t count, content = 0, about = 0, about_size = 0;

    void read(uint64_t at, void *to, uint64_t n) {
        if (at > size || n > size - at) die("the package is cut short");
        f.clear(); f.seekg(std::streamoff(at)); f.read(static_cast<char *>(to), std::streamsize(n));
        if (!f) die("reading the package failed");
    }
    explicit Package(const fs::path &p) : f(p, std::ios::binary | std::ios::ate) {
        if (!f) die("cannot open the package");
        size = uint64_t(f.tellg());
        read(0, &h, sizeof h); read(sizeof h, &x, sizeof x);
        if (byte_swap(h.magic) != 0x7F504B47 || byte_swap(x.magic) != 0x7F657874) die("this is no PS Vita package");
        if (size < byte_swap(h.total_size)) die("the package is not downloaded completely");
        data = byte_swap(h.data_offset); count = byte_swap(h.file_count);
        uint64_t at = byte_swap(h.info_offset);
        for (uint32_t i = 0, n = byte_swap(h.info_count); i < n; i++) {
            uint32_t b[4]; read(at, b, sizeof b);
            if (byte_swap(b[0]) == 2) content = byte_swap(b[2]);
            if (byte_swap(b[0]) == 13) items = byte_swap(b[2]);
            if (byte_swap(b[0]) == 14) { about = byte_swap(b[2]); about_size = byte_swap(b[3]); }
            at += 8 + uint64_t(byte_swap(b[1]));
        }
        if (content != 0x15) die("the package holds no game (add-ons and themes are not handled)");
        if (uint64_t(count) * sizeof(PkgEntry) > size) die("the package is damaged");
        const uint8_t *k = nullptr;
        switch (byte_swap(x.data_type2) & 7) { case 2: k = pkg_vita_2; break; case 3: k = pkg_vita_3; break; case 4: k = pkg_vita_4; break; default: die("unknown package key"); }
        EVP_CIPHER_CTX *c = EVP_CIPHER_CTX_new(); int n = 0;
        const bool ok = EVP_EncryptInit_ex(c, EVP_aes_128_ecb(), nullptr, k, nullptr) == 1 && EVP_CIPHER_CTX_set_padding(c, 0) == 1 && EVP_EncryptUpdate(c, aes.key, &n, h.pkg_data_iv, 16) == 1 && n == 16;
        EVP_CIPHER_CTX_free(c);
        if (!ok) die("AES failed");
        memcpy(aes.iv, h.pkg_data_iv, 16);
    }
    std::string category() { // from the package's param.sfo: "gd" the game, "gp" an update
        if (about_size < 20 || about_size > 1 << 20) return "";
        std::vector<char> b(about_size); read(about, b.data(), b.size());
        const auto word = [&](size_t i) { uint32_t v = 0; if (i + 4 <= b.size()) memcpy(&v, &b[i], 4); return v; };
        const auto text = [&](size_t i) { return i < b.size() ? std::string(&b[i], strnlen(&b[i], b.size() - i)) : std::string(); };
        for (size_t i = 0, n = std::min<size_t>(word(16), b.size() / 16); i < n; i++)
            if (text(size_t(word(8)) + (word(20 + 16 * i) & 0xFFFF)) == "CATEGORY") return text(size_t(word(12)) + word(32 + 16 * i));
        return "";
    }
    std::string id() const { return std::string(h.content_id, strnlen(h.content_id, sizeof h.content_id)); }
    void part(uint64_t at, void *to, uint64_t n) { read(data + at, to, n); aes.at(at); aes.run(static_cast<uint8_t *>(to), n); }
};

// A name from the package, kept inside the folder we unpack to.
static fs::path inside(const std::string &name) {
    const fs::path p = fs::path(name).lexically_normal();
    if (name.empty() || name.find('\0') != std::string::npos || name.find('\\') != std::string::npos || p.is_absolute() || p.begin() == p.end() || *p.begin() == "..") die("the package holds a file with a bad name");
    return p;
}

static void extract(Package &p, const fs::path &to) {
    std::vector<uint8_t> buf(1 << 20);
    uint64_t done = 0; int shown = -1;
    for (uint32_t i = 0; i < p.count; i++) {
        PkgEntry e; p.part(p.items + uint64_t(i) * sizeof e, &e, sizeof e);
        const uint32_t len = byte_swap(e.name_size), type = byte_swap(e.type) & 0xFF;
        if (len > 4096) die("the package holds a file with a bad name");
        std::string name(len, 0); p.part(byte_swap(e.name_offset), name.data(), len);
        const fs::path out = to / inside(name);
        if (type == 4 || type == 18) { fs::create_directories(out); continue; }
        fs::create_directories(out.parent_path());
        std::ofstream o(out, std::ios::binary);
        uint64_t at = byte_swap(e.data_offset), left = byte_swap(e.data_size);
        if (at > p.size || left > p.size) die("the package is cut short");
        if (left > p.size - done) die("the package is damaged"); // no package holds more than its own size
        for (; left; ) {
            const uint64_t n = std::min<uint64_t>(left, buf.size());
            p.part(at, buf.data(), n); o.write(reinterpret_cast<char *>(buf.data()), std::streamsize(n));
            at += n; left -= n; done += n;
            if (const int now = int(done * 100 / p.size); now != shown) { shown = now; std::cerr << "unpacking " << now << "%\n"; }
        }
        if (o.flush(); !o) die("writing " + out.string() + " failed (disk full?)");
    }
}

static std::vector<uint8_t> whole(const fs::path &p) {
    std::ifstream f(p, std::ios::binary);
    if (!f) die("cannot open " + p.string());
    return { std::istreambuf_iterator<char>(f), {} };
}

// The licence as its 512 bytes; a zRIF text is turned into them first.
static SceNpDrmLicense licence(const fs::path &p) {
    std::error_code none; if (fs::file_size(p, none) > 4096) die("the licence is neither a 512-byte work.bin/.rif nor a zRIF text");
    std::vector<uint8_t> b = whole(p);
    if (b.size() != sizeof(SceNpDrmLicense)) {
        std::string z; for (const uint8_t c : b) if (!isspace(c)) z += char(c);
        if (z.empty() || z.size() > 680 || z.find_first_not_of("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/=") != std::string::npos) die("the licence is neither a 512-byte work.bin/.rif nor a zRIF text");
        char packed[512]; base64_decodestate s; base64_init_decodestate(&s); // 680 letters are 510 bytes
        const int n = base64_decode_block(z.data(), int(z.size()), packed, &s);
        b.assign(sizeof(SceNpDrmLicense), 0);
        if (n <= 0 || inflateKey(reinterpret_cast<uint8_t *>(packed), size_t(n), b.data(), b.size()) != int(b.size())) die("the zRIF text is damaged or incomplete");
    }
    SceNpDrmLicense l; memcpy(&l, b.data(), sizeof l);
    for (size_t i = 0; i < strnlen(l.content_id, sizeof l.content_id); i++) if (l.content_id[i] < 33 || l.content_id[i] > 126) die("the licence is damaged");
    return l;
}

static void program(const fs::path &from, const fs::path &to, const uint8_t *key) {
    const std::vector<uint8_t> plain = decrypt_fself(whole(from), key);
    if (plain.empty()) die("could not decrypt " + from.filename().string());
    std::ofstream o(to, std::ios::binary); o.write(reinterpret_cast<const char *>(plain.data()), std::streamsize(plain.size()));
    if (o.flush(); !o) die("writing " + to.string() + " failed");
}

// The libraries trust what the files say about themselves: a damaged one can crash them. In a process of its own that is a failure like any other.
template <class F> static void apart(const char *failed, F work) {
    std::cerr.flush(); std::cout.flush();
    const pid_t child = fork();
    if (child < 0) die("cannot start a process");
    if (!child) {
        int rc = 1;
        try { work(); rc = 0; } catch (const std::exception &e) { std::cerr << e.what() << "\n"; }
        std::cerr.flush(); _exit(rc);
    }
    int status = 0; while (waitpid(child, &status, 0) < 0) if (errno != EINTR) die("lost a process");
    if (!WIFEXITED(status) || WEXITSTATUS(status)) die(failed);
}

int main(int argc, char **argv) {
    if (argc != 4) { std::cerr << "usage: vitaunpack <game.pkg or update.pkg> <work.bin, .rif or zRIF text file> <new folder>\n"; return 2; }
    const fs::path out = argv[3];
    std::error_code bad;
    if (fs::exists(out, bad) && !(fs::is_directory(out, bad) && fs::is_empty(out, bad) && !bad)) { std::cerr << out.string() << " is not an empty folder\n"; return 2; }
    try {
        fs::create_directories(out);
        Package p(argv[1]);
        const SceNpDrmLicense l = licence(argv[2]);
        const std::string mine(l.content_id, strnlen(l.content_id, sizeof l.content_id));
        if (mine != p.id()) die("the licence is for " + mine + ", the package is " + p.id());
        const fs::path app = out / "app";
        extract(p, app);
        std::cerr << "decrypting the files\n";
        const fs::path t = out / "licence.rif";
        { std::ofstream o(t, std::ios::binary); o.write(reinterpret_cast<const char *>(&l), sizeof l); }
        apart("the files could not be decrypted: wrong licence, damaged package or full disk", [&] { Quiet q(app);
        std::string z; { std::ifstream f(t, std::ios::binary | std::ios::ate); z = rif2zrif(f); }
        fs::remove(t);
        std::string src = app.string(), dst = src, none;
        if (execute(z, src, dst, F00DEncryptorTypes::native, none) < 0) die("the game's file table does not fit"); });
        std::cerr << "decrypting the programs\n";
        apart("the programs could not be decrypted: damaged package or full disk", [&] {
            if (p.category() != "gp" || fs::exists(app / "eboot.bin")) program(app / "eboot.bin", out / "eboot.bin", l.key);
            if (fs::exists(app / "sce_module/libc.suprx")) program(app / "sce_module/libc.suprx", out / "libc.suprx", l.key); });
        std::cout << p.id() << " " << p.category() << "\n"; // gd: the game, gp: an update
    } catch (const std::exception &e) {
        std::cerr << "failed: " << e.what() << "\n";
        std::error_code ignore; for (const char *n : { "app", "eboot.bin", "libc.suprx", "licence.rif" }) fs::remove_all(out / n, ignore);
        return 1;
    }
    return 0;
}
