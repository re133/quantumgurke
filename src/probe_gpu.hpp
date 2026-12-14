// Separate executable: a broken driver cannot take down the Python process.
#include <chrono>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <vector>

#define CHECK(expr)                                                                                \
    do {                                                                                           \
        auto status = (expr);                                                                      \
        if (status != GPU(Success))                                                                \
            throw std::runtime_error(GPU(GetErrorString)(status));                                 \
    } while (false)

constexpr int count = 1 << 18;
constexpr int steps = 1024;

template <typename T> __global__ void smoke(T *output) {
    const auto i = blockIdx.x * blockDim.x + threadIdx.x;
    T x = T(i & 15);
    for (int j = 0; j < steps; ++j)
        x = x * T(0.999) + T(0.001);
    output[i] = x;
}

template <typename T> double rate() {
    T *output = nullptr;
    CHECK(GPU(Malloc)(reinterpret_cast<void **>(&output), count * sizeof(T)));
    smoke<T><<<count / 256, 256>>>(output);
    CHECK(GPU(DeviceSynchronize)());
    const auto start = std::chrono::steady_clock::now();
    for (int i = 0; i < 4; ++i)
        smoke<T><<<count / 256, 256>>>(output);
    CHECK(GPU(DeviceSynchronize)());
    const double seconds =
        std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
    std::vector<T> host(count);
    CHECK(GPU(Memcpy)(host.data(), output, count * sizeof(T), GPU(MemcpyDeviceToHost)));
    CHECK(GPU(Free)(output));
    const double decay = std::pow(0.999, steps);
    for (int i = 0; i < count; ++i) {
        double expected = 1.0 + ((i & 15) - 1.0) * decay;
        if (!(std::abs(host[i] - expected) < (sizeof(T) == 4 ? QG_FLOAT_ERROR : QG_DOUBLE_ERROR)))
            throw std::runtime_error("GPU validation failed");
    }
    return 8.0 * count * steps / seconds;
}

int main() try {
    int devices = 0;
    CHECK(GPU(GetDeviceCount)(&devices));
    if (!devices)
        throw std::runtime_error("no GPU");
    std::cout << "[";
    for (int i = 0; i < devices; ++i) {
        CHECK(GPU(SetDevice)(i));
        DeviceProperties prop{};
        CHECK(GPU(GetDeviceProperties)(&prop, i));
        const double fp32 = rate<float>(), fp64 = rate<double>();
        size_t free, total;
        CHECK(GPU(MemGetInfo)(&free, &total));
        if (i)
            std::cout << ",";
        std::cout << "{\"name\":" << std::quoted(prop.name) << ",\"total\":" << total
                  << ",\"free\":" << free << ",\"fp32_flops\":" << fp32
                  << ",\"fp64_flops\":" << fp64 << "}";
    }
    std::cout << "]\n";
    return 0;
} catch (const std::exception &e) {
    std::cerr << e.what() << '\n';
    return 1;
}
