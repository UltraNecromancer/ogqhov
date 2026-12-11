// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
#include "../include/rdtsc.hpp"
#include "../include/histogram.hpp"
#include "../include/cpu_utils.hpp"
#include "../include/bench_runner.hpp"
#include "../include/bench_config.hpp"
#include "../include/report_collector.hpp"

#include <cstdint>
#include <cstdio>
#include <cstring>
#include <array>
#include <atomic>

// order placement latency: decision -> serialize -> gateway submission -> ACK.
//
// distinct from tick_to_trade. that measures "how fast can I decide what to do".
// this measures "how fast can I actually do it" the mechanical cost of
// getting an order into the gateway queue and reading the confirmation back.
//
// wire format: fixed-width binary, 32 bytes per order.
// not FIX. FIX has variable-length fields and a checksum that requires
// scanning the whole message. nobody uses FIX on the hot path anymore.
//
// gateway simulation: pre-allocated ring buffer of 256 slots.
// submission = write to next slot + bump head (no syscall, no kernel crossing).
// ACK = read from a pre-populated response slot (simulates loopback).
//
// three sub-benchmarks, each adding one layer:
//   placement_serialize  -- just build the wire message
//   placement_submit     -- serialize + write to ring buffer
//   placement_roundtrip  -- serialize + submit + read ACK

namespace bench {
namespace order_placement {

struct alignas(32) WireOrder {
    uint8_t  msg_type{0x01};
    uint8_t  side{0};
    uint8_t  tif{0};        // 0=GTC 1=IOC 2=FOK
    uint8_t  _pad{0};
    uint32_t checksum{0};
    uint64_t order_id{0};
    double   price{0.0};
    double   qty{0.0};
};
static_assert(sizeof(WireOrder) == 32, "wire format size changed");

struct alignas(32) WireAck {
    uint8_t  status{0};     // 0=accepted 1=rejected
    uint8_t  _pad[7]{};
    uint64_t order_id{0};
    uint64_t exchange_ts{0};
    uint64_t gateway_ts{0};
};
static_assert(sizeof(WireAck) == 32);

static constexpr uint32_t kRingSize = 256;  // power of 2
static constexpr uint32_t kRingMask = kRingSize - 1;

struct alignas(64) GatewayRing {
    WireOrder slots[kRingSize]{};
    std::atomic<uint32_t> head{0};
};

struct alignas(64) AckRing {
    WireAck  slots[kRingSize]{};
    std::atomic<uint32_t> tail{0};
};

static void serialize(WireOrder& out, uint64_t oid,
                      double price, double qty, uint8_t side) noexcept {
    out.msg_type = 0x01;
    out.side     = side;
    out.tif      = 0x01;
    out._pad     = 0;
    out.order_id = oid;
    out.price    = price;
    out.qty      = qty;

    // xor checksum over the first 28 bytes. fast enough, not cryptographic.
    // TODO: benchmark CRC32C here. _mm_crc32_u64 on SSE4.2 is ~1 cycle/4 bytes.
    // at 28 bytes probably not worth the ifdef but worth knowing the number.
    uint32_t csum = 0;
    const uint8_t* raw = reinterpret_cast<const uint8_t*>(&out);
    for (uint32_t i = 0; i < 28; ++i) csum ^= raw[i];
    out.checksum = csum;
}

static void submit(GatewayRing& ring, const WireOrder& order) noexcept {
    const uint32_t slot = ring.head.fetch_add(1, std::memory_order_relaxed) & kRingMask;
    memcpy(&ring.slots[slot], &order, sizeof(WireOrder));
    // in production: write() / sendmsg() here. we're measuring queue cost only.
}

static bool read_ack(AckRing& ring, uint64_t expected_id) noexcept {
    const uint32_t slot = ring.tail.fetch_add(1, std::memory_order_relaxed) & kRingMask;
    return ring.slots[slot].status == 0 && ring.slots[slot].order_id == expected_id;
}

static void seed_ack_ring(AckRing& ring, uint64_t base_id) noexcept {
    for (uint32_t i = 0; i < kRingSize; ++i) {
        ring.slots[i].status      = 0;
        ring.slots[i].order_id    = base_id + i;
        ring.slots[i].exchange_ts = 1234567890ULL;
        ring.slots[i].gateway_ts  = 1234567891ULL;
    }
}

static BenchConfig make_bc(const Config& cfg) noexcept {
    BenchConfig bc{};
    bc.warmup_iters    = cfg.run.warmup_iters;
    bc.measure_iters   = cfg.run.measure_iters;
    bc.pin_core        = cfg.run.pin_core;
    bc.spike_threshold = cfg.run.spike_threshold;
    return bc;
}

static void run_serialize(const Config& cfg) {
    alignas(32) WireOrder wire{};
    uint64_t oid = 1000;
    cache_warm_region(&wire, sizeof(wire));

    const auto hist = run_bench([&]() noexcept {
        serialize(wire, oid++, cfg.book.base_price, cfg.book.lot_size, 0);
    }, make_bc(cfg));

    const auto& tsc = global_tsc();
    const auto  rpt = LatencyReport::from_histogram(hist, tsc.ns_per_cycle, "placement_serialize");
    print_report(rpt);
    collect_report(rpt);
}

static void run_submit(const Config& cfg) {
    alignas(32) WireOrder  wire{};
    alignas(64) GatewayRing ring{};
    uint64_t oid = 1000;
    cache_warm_region(&wire, sizeof(wire));
    cache_warm_region(&ring, sizeof(ring));

    const auto hist = run_bench([&]() noexcept {
        serialize(wire, oid++, cfg.book.base_price, cfg.book.lot_size, 0);
        submit(ring, wire);
    }, make_bc(cfg));

    const auto& tsc = global_tsc();
    const auto  rpt = LatencyReport::from_histogram(hist, tsc.ns_per_cycle, "placement_submit");
    print_report(rpt);
    collect_report(rpt);
}

static void run_roundtrip(const Config& cfg) {
    alignas(32) WireOrder  wire{};
    alignas(64) GatewayRing out_ring{};
    alignas(64) AckRing     ack_ring{};
    uint64_t oid = 1000;

    seed_ack_ring(ack_ring, oid);
    cache_warm_region(&wire,     sizeof(wire));
    cache_warm_region(&out_ring, sizeof(out_ring));
    cache_warm_region(&ack_ring, sizeof(ack_ring));

    volatile bool sink = false;
    const auto hist = run_bench([&]() noexcept {
        serialize(wire, oid, cfg.book.base_price, cfg.book.lot_size, 0);
        submit(out_ring, wire);
        sink = read_ack(ack_ring, oid);
        ++oid;
    }, make_bc(cfg));

    (void)sink;

    const auto& tsc = global_tsc();
    const auto  rpt = LatencyReport::from_histogram(hist, tsc.ns_per_cycle, "placement_roundtrip");
    print_report(rpt);
    collect_report(rpt);
}

void run(const Config& cfg) {
    run_serialize(cfg);
    run_submit(cfg);
    run_roundtrip(cfg);
}

} // namespace order_placement
} // namespace bench

void bench_order_placement(const bench::Config& cfg) {
    bench::order_placement::run(cfg);
}
