using System.Collections.Concurrent;
using Microsoft.Extensions.Logging;

namespace WorkSpaceManager.BookingService.IntegrationTests;

/// <summary>Guarda los errores que registra el servicio para mostrarlos si falla una prueba.</summary>
public sealed class ErrorLogCapture : ILoggerProvider
{
    public static readonly ConcurrentQueue<string> Errors = new();

    public ILogger CreateLogger(string categoryName) => new Logger(categoryName);

    public void Dispose() { }

    private sealed class Logger(string category) : ILogger
    {
        public IDisposable? BeginScope<TState>(TState state) where TState : notnull => null;
        public bool IsEnabled(LogLevel logLevel) => logLevel >= LogLevel.Error;
        public void Log<TState>(LogLevel logLevel, EventId eventId, TState state, Exception? exception, Func<TState, Exception?, string> formatter)
        {
            if (IsEnabled(logLevel))
                Errors.Enqueue($"{category}: {formatter(state, exception)} {exception}");
        }
    }
}
