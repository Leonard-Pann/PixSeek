using Microsoft.ML.OnnxRuntime;
using Microsoft.ML.OnnxRuntime.Tensors;
using Microsoft.ML.Tokenizers;
using PixSeek.AI;
using PixSeek.Core;

namespace PixSeek.Mobile;

/// <summary>The same multilingual CLIP space, with a fully managed SentencePiece Unigram tokenizer.</summary>
public sealed class MobileEmbeddingService(ModelManager models, IImageTensorSource images) : ILocalEmbeddingService, IDisposable
{
    private readonly SemaphoreSlim _gate = new(1);
    private InferenceSession? _visual, _textual;
    private SentencePieceTokenizer? _tokenizer;
    public bool IsReady => _visual != null && _textual != null && _tokenizer != null;
    public async Task InitializeAsync(CancellationToken ct = default)
    {
        await EnsureEncoderAsync(false, ct);
        await EnsureEncoderAsync(true, ct);
    }

    private bool _validated;
    private async Task EnsureEncoderAsync(bool text, CancellationToken ct)
    {
        await _gate.WaitAsync(ct);
        try
        {
            if ((text ? _textual : _visual) != null) return;
            if (!_validated)
            {
                OrtEnv.Instance().DisableTelemetryEvents();
                await models.ValidateAsync(ct);
                _validated = true;
            }
            await Task.Run(() =>
            {
                using var options = new SessionOptions
                {
                    IntraOpNumThreads = Math.Clamp(Environment.ProcessorCount / 2, 1, 3),
                    InterOpNumThreads = 1,
                    GraphOptimizationLevel = GraphOptimizationLevel.ORT_ENABLE_ALL,
                    EnableCpuMemArena = false
                };
                options.AddSessionConfigEntry("session.intra_op.allow_spinning", "0");
                if (text && _tokenizer == null)
                {
                    using var input = File.OpenRead(Path.Combine(models.DirectoryPath, "textual/sentencepiece.model"));
                    _tokenizer = SentencePieceTokenizer.Create(input, true, true, new Dictionary<string, int> { ["<s>"] = 0, ["<pad>"] = 1, ["</s>"] = 2, ["<unk>"] = 3, ["<mask>"] = 250001 });
                }
                var session = new InferenceSession(Path.Combine(models.DirectoryPath, text ? "textual" : "visual", "model.onnx"), options);
                if (!session.OutputMetadata.Values.Any(x => x.Dimensions.LastOrDefault() == models.Manifest.Dimensions))
                {
                    session.Dispose();
                    throw new InvalidDataException("Invalid model dimensions.");
                }
                if (text) _textual = session; else _visual = session;
            }, ct);
        }
        finally { _gate.Release(); }
    }
    public async Task<float[]> GenerateImageEmbeddingAsync(string uri, CancellationToken ct)
    {
        await EnsureEncoderAsync(false, ct);
        var rgb = await images.ReadModelRgbAsync(uri, ct);
        var values = EmbeddingMath.PreprocessRgb(rgb);
        await _gate.WaitAsync(ct);
        try { return await Task.Run(() => Run(_visual!, [NamedOnnxValue.CreateFromTensor(_visual!.InputMetadata.Keys.First(), new DenseTensor<float>(values, [1, 3, 224, 224]))], ct), ct); }
        finally { _gate.Release(); }
    }
    public async Task<float[]> GenerateTextEmbeddingAsync(string text, CancellationToken ct)
    {
        if (string.IsNullOrWhiteSpace(text)) throw new ArgumentException("Empty search.");
        await EnsureEncoderAsync(true, ct);
        await _gate.WaitAsync(ct);
        try
        {
            return await Task.Run(() =>
            {
                var fixedLength = _textual!.InputMetadata.Values.First(m => m.Dimensions.Length == 2).Dimensions.Last();
                var ids = _tokenizer!.EncodeToIds(text).Take(fixedLength > 0 ? fixedLength : 77).Select(x => (long)x).ToArray();
                ids[^1] = 2;
                var length = fixedLength > 0 ? fixedLength : ids.Length;
                var tokens = Enumerable.Repeat(1L, length).ToArray();
                Array.Copy(ids, tokens, Math.Min(length, ids.Length));
                var mask = Enumerable.Range(0, length).Select(i => i < ids.Length ? 1L : 0L).ToArray();
                var inputs = _textual.InputMetadata.Keys.Select(name =>
                {
                    if (name == "word_vectors")
                        return NamedOnnxValue.CreateFromTensor(name, ReadWords(tokens, ct));
                    var values = name.Contains("mask", StringComparison.Ordinal) ? mask :
                        name.Contains("token_type", StringComparison.Ordinal) ? new long[length] : tokens;
                    return _textual.InputMetadata[name].ElementType == typeof(int)
                        ? NamedOnnxValue.CreateFromTensor(name, new DenseTensor<int>(values.Select(v => (int)v).ToArray(), [1, length]))
                        : NamedOnnxValue.CreateFromTensor(name, new DenseTensor<long>(values, [1, length]));
                }).ToArray();
                return Run(_textual, inputs, ct);
            }, ct);
        }
        finally { _gate.Release(); }
    }
    // The FP32 package stores XLM-R's original Gather table separately. A short query
    // reads only a few 3 KiB rows instead of keeping the full vocabulary in memory.
    private DenseTensor<float> ReadWords(long[] tokens, CancellationToken ct)
    {
        const int width = 768;
        using var file = File.OpenRead(Path.Combine(models.DirectoryPath, "textual/words.f32"));
        var buffer = new float[tokens.Length * width];
        for (var i = 0; i < tokens.Length; i++)
        {
            ct.ThrowIfCancellationRequested();
            file.Position = checked(tokens[i] * width * sizeof(float));
            file.ReadExactly(System.Runtime.InteropServices.MemoryMarshal.AsBytes(buffer.AsSpan(i * width, width)));
        }
        return new(buffer, [1, tokens.Length, width]);
    }
    private float[] Run(InferenceSession session, IReadOnlyCollection<NamedOnnxValue> inputs, CancellationToken ct)
    {
        using var options = new RunOptions();
        using var cancel = ct.Register(() => options.Terminate = true);
        try
        {
            using var result = session.Run(inputs, session.OutputMetadata.Keys.ToArray(), options);
            ct.ThrowIfCancellationRequested();
            return EmbeddingMath.Normalize(result.First(x => x.AsTensor<float>().Length == models.Manifest.Dimensions).AsTensor<float>().ToArray());
        }
        catch (OnnxRuntimeException e) when (ct.IsCancellationRequested)
        {
            throw new OperationCanceledException("Inference cancelled.", e, ct);
        }
    }
    private void Release() { _visual?.Dispose(); _textual?.Dispose(); _visual = _textual = null; _tokenizer = null; }
    public void Dispose() { Release(); _gate.Dispose(); }
}
