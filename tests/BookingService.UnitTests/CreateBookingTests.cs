using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Logging.Abstractions;
using WorkSpaceManager.BookingService.Data;
using WorkSpaceManager.Shared.DTOs;
using WorkSpaceManager.Shared.Models;
using Xunit;
using Sut = WorkSpaceManager.BookingService.Services.BookingService;

namespace WorkSpaceManager.BookingService.UnitTests;

public class CreateBookingTests
{
    private static readonly Guid Tenant = Guid.NewGuid();
    private static readonly Guid User = Guid.NewGuid();

    private static BookingDbContext NewContext() =>
        new(new DbContextOptionsBuilder<BookingDbContext>()
            .UseInMemoryDatabase(Guid.NewGuid().ToString())
            .Options);

    private static Desk SeedDesk(BookingDbContext db, bool available = true)
    {
        var building = new Building { TenantId = Tenant, Name = "B1" };
        var floor = new Floor { TenantId = Tenant, BuildingId = building.Id, Name = "F1" };
        var desk = new Desk { TenantId = Tenant, FloorId = floor.Id, DeskNumber = "D-01", IsAvailable = available };
        db.AddRange(building, floor, desk);
        db.SaveChanges();
        return desk;
    }

    private static CreateBookingRequest Request(Guid? deskId, int startHour = 9, int endHour = 11) => new()
    {
        DeskId = deskId,
        BookingDate = DateTime.UtcNow.Date.AddDays(1),
        StartTime = TimeSpan.FromHours(startHour),
        EndTime = TimeSpan.FromHours(endHour)
    };

    [Fact]
    public async Task Rejects_request_without_resource()
    {
        using var db = NewContext();
        var sut = new Sut(db, NullLogger<Sut>.Instance);

        var result = await sut.CreateBookingAsync(User, Tenant, Request(null));

        Assert.False(result.Success);
    }

    [Fact]
    public async Task Rejects_end_time_before_start_time()
    {
        using var db = NewContext();
        var desk = SeedDesk(db);
        var sut = new Sut(db, NullLogger<Sut>.Instance);

        var result = await sut.CreateBookingAsync(User, Tenant, Request(desk.Id, 12, 10));

        Assert.False(result.Success);
    }

    [Fact]
    public async Task Rejects_unavailable_desk()
    {
        using var db = NewContext();
        var desk = SeedDesk(db, available: false);
        var sut = new Sut(db, NullLogger<Sut>.Instance);

        var result = await sut.CreateBookingAsync(User, Tenant, Request(desk.Id));

        Assert.False(result.Success);
    }

    [Fact]
    public async Task Creates_confirmed_booking_for_free_desk()
    {
        using var db = NewContext();
        var desk = SeedDesk(db);
        var sut = new Sut(db, NullLogger<Sut>.Instance);

        var result = await sut.CreateBookingAsync(User, Tenant, Request(desk.Id));

        Assert.True(result.Success);
        var stored = await db.Bookings.SingleAsync();
        Assert.Equal(BookingStatus.Confirmed, stored.Status);
    }

    [Fact]
    public async Task Rejects_overlapping_booking_on_same_desk()
    {
        using var db = NewContext();
        var desk = SeedDesk(db);
        var sut = new Sut(db, NullLogger<Sut>.Instance);
        await sut.CreateBookingAsync(User, Tenant, Request(desk.Id, 9, 11));

        var result = await sut.CreateBookingAsync(Guid.NewGuid(), Tenant, Request(desk.Id, 10, 12));

        Assert.False(result.Success);
    }

    [Fact]
    public async Task Allows_consecutive_bookings_on_same_desk()
    {
        using var db = NewContext();
        var desk = SeedDesk(db);
        var sut = new Sut(db, NullLogger<Sut>.Instance);
        await sut.CreateBookingAsync(User, Tenant, Request(desk.Id, 9, 11));

        var result = await sut.CreateBookingAsync(Guid.NewGuid(), Tenant, Request(desk.Id, 11, 13));

        Assert.True(result.Success);
    }
}
