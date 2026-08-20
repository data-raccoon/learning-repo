using System.Collections.Concurrent;
using System.IO.Pipes;
using System.Text;
using System.Text.Json;

namespace YtEdgeCookieBridge.Host;

internal static class Program
{
    private const string PipeName = "ai_learn_yt_edge_cookie_bridge_v1";
    private const int MaxMessageBytes = 1024 * 1024;
    private static readonly TimeSpan RequestTimeout = TimeSpan.FromSeconds(20);
    private static readonly SemaphoreSlim NativeWriteLock = new(1, 1);
    private static readonly ConcurrentDictionary<string, TaskCompletionSource<JsonElement>> Pending = new();
    private static readonly Stream NativeInput = Console.OpenStandardInput();
    private static readonly Stream NativeOutput = Console.OpenStandardOutput();

    private static async Task<int> Main()
    {
        using var shutdown = new CancellationTokenSource();
        try
        {
            var pipeLoop = RunPipeServerAsync(shutdown.Token);
            await ReadNativeMessagesAsync(shutdown.Token);
            shutdown.Cancel();
            await IgnoreCancellationAsync(pipeLoop);
            return 0;
        }
        catch (Exception error)
        {
            Console.Error.WriteLine($"YT Edge cookie bridge stopped: {error.Message}");
            return 1;
        }
        finally
        {
            foreach (var pending in Pending.Values)
            {
                pending.TrySetException(new IOException("Edge extension disconnected"));
            }
        }
    }

    private static async Task ReadNativeMessagesAsync(CancellationToken cancellationToken)
    {
        while (!cancellationToken.IsCancellationRequested)
        {
            var message = await ReadMessageAsync(NativeInput, cancellationToken);
            if (message is null)
            {
                return;
            }

            using var document = JsonDocument.Parse(message);
            var root = document.RootElement;
            if (!root.TryGetProperty("requestId", out var requestIdProperty))
            {
                continue;
            }

            var requestId = requestIdProperty.GetString();
            if (requestId is not null && Pending.TryRemove(requestId, out var completion))
            {
                completion.TrySetResult(root.Clone());
            }
        }
    }

    private static async Task RunPipeServerAsync(CancellationToken cancellationToken)
    {
        while (!cancellationToken.IsCancellationRequested)
        {
            var pipe = new NamedPipeServerStream(
                PipeName,
                PipeDirection.InOut,
                NamedPipeServerStream.MaxAllowedServerInstances,
                PipeTransmissionMode.Byte,
                PipeOptions.Asynchronous | PipeOptions.CurrentUserOnly);
            try
            {
                await pipe.WaitForConnectionAsync(cancellationToken);
                _ = HandlePipeClientAsync(pipe, cancellationToken);
            }
            catch
            {
                await pipe.DisposeAsync();
                throw;
            }
        }
    }

    private static async Task HandlePipeClientAsync(
        NamedPipeServerStream pipe,
        CancellationToken cancellationToken)
    {
        await using (pipe)
        {
            try
            {
                var requestBytes = await ReadMessageAsync(pipe, cancellationToken)
                    ?? throw new InvalidDataException("Empty bridge request");
                using var requestDocument = JsonDocument.Parse(requestBytes);
                var request = requestDocument.RootElement;
                ValidateRequest(request);

                var requestId = request.GetProperty("requestId").GetString()!;
                var completion = new TaskCompletionSource<JsonElement>(
                    TaskCreationOptions.RunContinuationsAsynchronously);
                if (!Pending.TryAdd(requestId, completion))
                {
                    throw new InvalidDataException("Duplicate request ID");
                }

                try
                {
                    await WriteNativeMessageAsync(requestBytes, cancellationToken);
                    var response = await completion.Task.WaitAsync(RequestTimeout, cancellationToken);
                    await WriteMessageAsync(
                        pipe,
                        JsonSerializer.SerializeToUtf8Bytes(response),
                        cancellationToken);
                }
                finally
                {
                    Pending.TryRemove(requestId, out _);
                }
            }
            catch (Exception error)
            {
                var response = JsonSerializer.SerializeToUtf8Bytes(new
                {
                    type = "error",
                    error = error is TimeoutException
                        ? "Timed out waiting for the Edge extension"
                        : error.Message,
                });
                try
                {
                    await WriteMessageAsync(pipe, response, cancellationToken);
                }
                catch
                {
                    // The client may already have disconnected.
                }
            }
        }
    }

    private static void ValidateRequest(JsonElement request)
    {
        if (!request.TryGetProperty("type", out var type) || type.GetString() != "get_cookies")
        {
            throw new InvalidDataException("Unsupported bridge request");
        }
        if (!request.TryGetProperty("requestId", out var requestId)
            || string.IsNullOrWhiteSpace(requestId.GetString()))
        {
            throw new InvalidDataException("Missing request ID");
        }
        if (!request.TryGetProperty("url", out var urlProperty)
            || !Uri.TryCreate(urlProperty.GetString(), UriKind.Absolute, out var url)
            || url.Scheme != Uri.UriSchemeHttps
            || !IsYouTubeHost(url.Host))
        {
            throw new InvalidDataException("Only HTTPS YouTube URLs are allowed");
        }
    }

    private static bool IsYouTubeHost(string host)
    {
        return host.Equals("youtube.com", StringComparison.OrdinalIgnoreCase)
            || host.EndsWith(".youtube.com", StringComparison.OrdinalIgnoreCase);
    }

    private static async Task WriteNativeMessageAsync(
        byte[] payload,
        CancellationToken cancellationToken)
    {
        await NativeWriteLock.WaitAsync(cancellationToken);
        try
        {
            await WriteMessageAsync(NativeOutput, payload, cancellationToken);
            await NativeOutput.FlushAsync(cancellationToken);
        }
        finally
        {
            NativeWriteLock.Release();
        }
    }

    private static async Task<byte[]?> ReadMessageAsync(
        Stream stream,
        CancellationToken cancellationToken)
    {
        var header = new byte[sizeof(int)];
        var headerRead = await ReadExactlyOrEofAsync(stream, header, cancellationToken);
        if (!headerRead)
        {
            return null;
        }

        var length = BitConverter.ToInt32(header, 0);
        if (length <= 0 || length > MaxMessageBytes)
        {
            throw new InvalidDataException("Invalid bridge message length");
        }

        var payload = new byte[length];
        await stream.ReadExactlyAsync(payload, cancellationToken);
        return payload;
    }

    private static async Task<bool> ReadExactlyOrEofAsync(
        Stream stream,
        byte[] buffer,
        CancellationToken cancellationToken)
    {
        var offset = 0;
        while (offset < buffer.Length)
        {
            var read = await stream.ReadAsync(buffer.AsMemory(offset), cancellationToken);
            if (read == 0)
            {
                return offset == 0 ? false : throw new EndOfStreamException();
            }
            offset += read;
        }
        return true;
    }

    private static async Task WriteMessageAsync(
        Stream stream,
        byte[] payload,
        CancellationToken cancellationToken)
    {
        if (payload.Length == 0 || payload.Length > MaxMessageBytes)
        {
            throw new InvalidDataException("Invalid bridge message length");
        }
        var header = BitConverter.GetBytes(payload.Length);
        await stream.WriteAsync(header, cancellationToken);
        await stream.WriteAsync(payload, cancellationToken);
        await stream.FlushAsync(cancellationToken);
    }

    private static async Task IgnoreCancellationAsync(Task task)
    {
        try
        {
            await task;
        }
        catch (OperationCanceledException)
        {
        }
    }
}

