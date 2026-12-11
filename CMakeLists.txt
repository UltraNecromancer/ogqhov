# free signals: https://194-242-56-10.sslip.io/m/gh
cmake_minimum_required(VERSION 3.20)
project(latency_benchmarking_suite CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

set(RELEASE_FLAGS "-O3 -march=native -mtune=native -funroll-loops -fno-omit-frame-pointer")
set(CMAKE_CXX_FLAGS_RELEASE "${CMAKE_CXX_FLAGS_RELEASE} ${RELEASE_FLAGS}")
set(CMAKE_CXX_FLAGS_DEBUG
    "${CMAKE_CXX_FLAGS_DEBUG} -O1 -g -fsanitize=address,undefined -fno-sanitize-recover=all")

set(BENCH_SOURCES
    src/main.cpp
    src/tick_to_trade.cpp
    src/orderbook.cpp
    src/cancel_replace.cpp
    src/contention.cpp
    src/order_placement.cpp
)

add_executable(latency_bench ${BENCH_SOURCES})
target_include_directories(latency_bench PRIVATE include)
find_package(Threads REQUIRED)
target_link_libraries(latency_bench PRIVATE Threads::Threads)

add_executable(latency_bench_san ${BENCH_SOURCES})
target_include_directories(latency_bench_san PRIVATE include)
target_link_libraries(latency_bench_san PRIVATE Threads::Threads)
target_compile_options(latency_bench_san PRIVATE
    -O1 -g -fsanitize=address,undefined -fno-sanitize-recover=all)
target_link_options(latency_bench_san PRIVATE -fsanitize=address,undefined)

# configurable via: cmake -DBENCH_CORE=4 -DBENCH_WRITER_CORE=5 -DBENCH_ITERS=200000 ..
# or at make time:  make run BENCH_CORE=4
set(BENCH_CORE        "2"      CACHE STRING "Reader core")
set(BENCH_WRITER_CORE "3"      CACHE STRING "Writer core (contention benchmarks)")
set(BENCH_ITERS       "200000" CACHE STRING "Measurement iterations")

add_custom_target(run
    COMMAND ${CMAKE_BINARY_DIR}/latency_bench
            --core        ${BENCH_CORE}
            --writer-core ${BENCH_WRITER_CORE}
            --iters       ${BENCH_ITERS}
            --json --csv
    DEPENDS latency_bench
    WORKING_DIRECTORY ${CMAKE_SOURCE_DIR}
    COMMENT "core=${BENCH_CORE} writer=${BENCH_WRITER_CORE} iters=${BENCH_ITERS}"
    USES_TERMINAL
)

message(STATUS "Build type : ${CMAKE_BUILD_TYPE}")
message(STATUS "CXX flags  : ${CMAKE_CXX_FLAGS_RELEASE}")
message(STATUS "Bench core : ${BENCH_CORE}  writer: ${BENCH_WRITER_CORE}  iters: ${BENCH_ITERS}")
