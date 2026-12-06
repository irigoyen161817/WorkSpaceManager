using System.Net;
using System.Net.Http.Json;
using System.Text.Json;
using Microsoft.Extensions.DependencyInjection;
using WorkSpaceManager.BookingService.Data;
using WorkSpaceManager.Shared.Models;
using Xunit;

namespace WorkSpaceManager.BookingService.IntegrationTests;

public class BookingApiTests(BookingApiFactory factory) : IClassFixture<BookingApiFactory>
{
    private async Task<Guid> SeedDeskAsync()
    {
        using var scope = factory.Services.CreateScope();
        var db = scope.ServiceProvider.GetRequiredService<BookingDbContext>();
        var building = new Building { TenantId = BookingApiFactory.TenantId, Name = "Sede" };
        var floor = new Floor { TenantId = BookingApiFactory.TenantId, BuildingId = building.Id, Name = "Planta 1" };
        var desk = new Desk { TenantId = BookingApiFactory.TenantId, FloorId = floor.Id, DeskNumber = $"D-{Guid.NewGuid():N}"[..10] };
        db.AddRange(building, floor, desk);
        await db.SaveChangesAsync();
        return desk.Id;
    }

    [Fact]
    public async Task Health_endpoint_reports_database_connectivity()
    {
        var response = await factory.CreateClient().GetAsync("/health");

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        using var body = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
        Assert.Equal("Healthy", body.RootElement.GetProperty("status").GetString());
        Assert.True(body.RootElement.GetProperty("entries").EnumerateObject().Any());
    }

    [Fact]
    public async Task Booking_is_persisted_and_can_be_read_back()
    {
        var client = factory.CreateClient();
        var deskId = await SeedDeskAsync();

        var create = await client.PostAsJsonAsync("/api/bookings", new
        {
            deskId,
            bookingDate = DateTime.UtcNow.Date.AddDays(2),
            startTime = "09:00:00",
            endTime = "11:00:00",
            purpose = "integration test"
        });
        var payload = await create.Content.ReadAsStringAsync();
        Assert.True(create.StatusCode == HttpStatusCode.OK, $"{(int)create.StatusCode}: {payload} " + string.Join(" | ", ErrorLogCapture.Errors));

        using var body = JsonDocument.Parse(payload);
        var id = body.RootElement.GetProperty("data").GetProperty("id").GetGuid();

        var get = await client.GetAsync($"/api/bookings/{id}");
        Assert.Equal(HttpStatusCode.OK, get.StatusCode);
    }

    [Fact]
    public async Task Overlapping_booking_is_rejected_by_the_api()
    {
        var client = factory.CreateClient();
        var deskId = await SeedDeskAsync();
        var booking = new { deskId, bookingDate = DateTime.UtcNow.Date.AddDays(3), startTime = "09:00:00", endTime = "11:00:00" };

        await client.PostAsJsonAsync("/api/bookings", booking);
        var second = await client.PostAsJsonAsync("/api/bookings", booking);

        Assert.Equal(HttpStatusCode.BadRequest, second.StatusCode);
    }
}
