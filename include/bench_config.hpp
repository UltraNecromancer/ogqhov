#pragma once

#include <cstdint>
#include <string>

// all benchmark parameters in one place. nothing hardcoded in the bench files.
// populated by main.cpp from CLI args, then passed down.

namespace bench {

struct BookConfig {
    uint32_t depth{20};
    double   tick_size{0.5};
    double   lot_size{0.001};
    double   base_price{65000.0};
};

struct PricingConfig {
    double gamma{0.1};
    double sigma{0.002};
    double horizon_s{1.0};
    double half_spread_ticks{1.0};
    double reprice_threshold_ticks{0.5};
    double ofi_alpha{0.0002};
    double inventory{0.15};
};

struct RunConfig {
    uint32_t warmup_iters{10'000};
    uint32_t measure_iters{100'000};
    int      pin_core{2};
    int      writer_core{3};
    bool     set_rt_priority{false};
    double   spike_threshold{5.0};
};

struct OutputConfig {
    bool        json{false};
    bool        csv{false};
    std::string out_dir{"results"};
};

struct Config {
    RunConfig     run{};
    BookConfig    book{};
    PricingConfig pricing{};
    OutputConfig  output{};

    bool run_tick{true};
    bool run_book{true};
    bool run_cancel{true};
    bool run_contention{true};
    bool run_placement{true};
};

} // namespace bench
