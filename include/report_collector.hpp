#pragma once

#include "histogram.hpp"
#include <vector>

// global report store. bench files push here after each run so main.cpp
// can serialize to JSON/CSV. inline variables (C++17) give us exactly-once
// semantics across TUs without a separate .cpp.

namespace bench {
    inline std::vector<LatencyReport> g_collected_reports;

    inline void collect_report(const LatencyReport& r) {
        g_collected_reports.push_back(r);
    }
}
