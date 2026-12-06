using System.Security.Claims;
using System.Text.Encodings.Web;
using Microsoft.AspNetCore.Authentication;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Data.SqlClient;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;
using Testcontainers.MsSql;
using WorkSpaceManager.BookingService.Data;
using WorkSpaceManager.Shared.Models;
using Xunit;

namespace WorkSpaceManager.BookingService.IntegrationTests;

/// <summary>
/// Levanta el servicio real contra un SQL Server efímero en Docker. La autenticación
/// de Keycloak se sustituye por un esquema de pruebas que emite un usuario fijo.
/// </summary>
public sealed class BookingApiFactory : WebApplicationFactory<Program>, IAsyncLifetime
{
    public static readonly Guid TenantId = Guid.Parse("11111111-1111-1111-1111-111111111111");
    public static readonly Guid UserId = Guid.Parse("22222222-2222-2222-2222-222222222222");

    private readonly MsSqlContainer _sql = new MsSqlBuilder()
        .WithImage("mcr.microsoft.com/mssql/server:2022-latest")
        .Build();

    // Testcontainers apunta a la base master; el servicio necesita su propia base de datos.
    private string ConnectionString =>
        new SqlConnectionStringBuilder(_sql.GetConnectionString()) { InitialCatalog = "WSM_Booking_Test" }.ConnectionString;

    protected override void ConfigureWebHost(IWebHostBuilder builder)
    {
        builder.UseEnvironment("Testing");
        builder.ConfigureAppConfiguration((_, config) =>
            config.AddInMemoryCollection(new Dictionary<string, string?>
            {
                ["ConnectionStrings:DefaultConnection"] = ConnectionString,
                ["Keycloak:Authority"] = "http://localhost",
                ["Keycloak:Realm"] = "test",
                ["Keycloak:Audience"] = "test"
            }));

        builder.ConfigureLogging(logging => logging.AddProvider(new ErrorLogCapture()));
        builder.ConfigureServices(services =>
        {
            services.AddAuthentication(TestAuthHandler.SchemeName)
                .AddScheme<AuthenticationSchemeOptions, TestAuthHandler>(TestAuthHandler.SchemeName, _ => { });
            services.PostConfigure<AuthenticationOptions>(o =>
            {
                o.DefaultAuthenticateScheme = TestAuthHandler.SchemeName;
                o.DefaultChallengeScheme = TestAuthHandler.SchemeName;
                o.DefaultScheme = TestAuthHandler.SchemeName;
            });
        });
    }

    public async Task InitializeAsync()
    {
        await _sql.StartAsync();
        // El servicio no tiene migraciones de EF Core: al arrancar, Migrate() crea una base de datos
        // vacía (solo __EFMigrationsHistory). Se recrea con el esquema completo del modelo.
        using var scope = Services.CreateScope();
        var db = scope.ServiceProvider.GetRequiredService<BookingDbContext>().Database;
        await db.EnsureDeletedAsync();
        await db.EnsureCreatedAsync();

        // Las reservas tienen clave ajena a Users: el usuario del token debe existir.
        var context = scope.ServiceProvider.GetRequiredService<BookingDbContext>();
        context.Users.Add(new User
        {
            Id = UserId, TenantId = TenantId, EmployeeId = "E-0001", FirstName = "Ana", LastName = "Pruebas",
            Email = "ana.pruebas@example.test", KeycloakUserId = UserId.ToString()
        });
        await context.SaveChangesAsync();
    }

    async Task IAsyncLifetime.DisposeAsync()
    {
        await _sql.DisposeAsync();
        await base.DisposeAsync();
    }
}

internal sealed class TestAuthHandler(
    IOptionsMonitor<AuthenticationSchemeOptions> options,
    ILoggerFactory logger,
    UrlEncoder encoder) : AuthenticationHandler<AuthenticationSchemeOptions>(options, logger, encoder)
{
    public const string SchemeName = "Test";

    protected override Task<AuthenticateResult> HandleAuthenticateAsync()
    {
        var identity = new ClaimsIdentity(
        [
            new Claim("sub", BookingApiFactory.UserId.ToString()),
            new Claim("tenant_id", BookingApiFactory.TenantId.ToString())
        ], SchemeName);
        return Task.FromResult(AuthenticateResult.Success(new AuthenticationTicket(new ClaimsPrincipal(identity), SchemeName)));
    }
}
