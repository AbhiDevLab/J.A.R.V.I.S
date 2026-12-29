#include <jni.h>
#include "llama.h"
#include <algorithm>
#include <atomic>
#include <memory>
#include <string>
#include <vector>

// The activity uses one background executor. Only cancellation crosses threads.
namespace {
std::atomic_bool stopped{false};
using Model = std::unique_ptr<llama_model, decltype(&llama_model_free)>;
using Context = std::unique_ptr<llama_context, decltype(&llama_free)>;
using Sampler = std::unique_ptr<llama_sampler, decltype(&llama_sampler_free)>;

std::string bytes(JNIEnv* env, jbyteArray input) {
    std::string s(env->GetArrayLength(input), '\0');
    env->GetByteArrayRegion(input, 0, static_cast<jsize>(s.size()), reinterpret_cast<jbyte*>(s.data()));
    return s;
}
std::string infer(const std::string& path, const std::string& prompt) {
    static const bool ready = [] { llama_backend_init(); return true; }();
    (void)ready;
    auto modelParams = llama_model_default_params();
    modelParams.n_gpu_layers = 0;
    // mmap and release per request so an idle assistant doesn't pin model memory.
    Model model(llama_model_load_from_file(path.c_str(), modelParams), llama_model_free);
    if (!model) return {};
    const auto* vocab = llama_model_get_vocab(model.get());
    auto params = llama_context_default_params();
    params.n_ctx = 1536;
    params.n_batch = 128;
    params.n_threads = params.n_threads_batch = 3;
    params.abort_callback = [](void*) { return stopped.load(); };
    Context ctx(llama_init_from_model(model.get(), params), llama_free);
    if (!ctx) return {};
    std::vector<llama_token> tokens(prompt.size() + 8);
    const int n = llama_tokenize(vocab, prompt.data(), static_cast<int>(prompt.size()),
                                 tokens.data(), static_cast<int>(tokens.size()), false, true);
    if (n <= 0) return {};
    const int start = std::max(0, n - 1300);
    for (int i = start; i < n; i += 128) {
        auto batch = llama_batch_get_one(tokens.data() + i, std::min(128, n - i));
        if (stopped || llama_decode(ctx.get(), batch) != 0) return {};
    }
    Sampler sampler(llama_sampler_chain_init(llama_sampler_chain_default_params()), llama_sampler_free);
    llama_sampler_chain_add(sampler.get(), llama_sampler_init_penalties(64, 1.12f, 0.0f, 0.0f));
    llama_sampler_chain_add(sampler.get(), llama_sampler_init_greedy());
    std::string out;
    for (int i = 0; i < 224 && !stopped; ++i) {
        llama_token next = llama_sampler_sample(sampler.get(), ctx.get(), -1);
        if (llama_vocab_is_eog(vocab, next)) break;
        char piece[4096];
        const int size = llama_token_to_piece(vocab, next, piece, sizeof(piece), 0, false);
        if (size < 0) break;
        out.append(piece, size);
        auto batch = llama_batch_get_one(&next, 1);
        if (llama_decode(ctx.get(), batch) != 0) break;
    }
    return out;
}
}

extern "C" JNIEXPORT void JNICALL
Java_dev_abhilab_jarvis_LocalModel_stop(JNIEnv*, jclass) {
    stopped = true;
}
extern "C" JNIEXPORT jbyteArray JNICALL
Java_dev_abhilab_jarvis_LocalModel_generate(JNIEnv* env, jclass, jbyteArray name, jbyteArray input) {
    try {
        stopped = false;
        auto output = infer(bytes(env, name), bytes(env, input));
        auto result = env->NewByteArray(static_cast<jsize>(output.size()));
        if (result) env->SetByteArrayRegion(result, 0, static_cast<jsize>(output.size()),
                                             reinterpret_cast<const jbyte*>(output.data()));
        return result;
    } catch (...) {
        return nullptr;
    }
}
