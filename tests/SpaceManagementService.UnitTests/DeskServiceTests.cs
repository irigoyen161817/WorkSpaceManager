using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Logging.Abstractions;
using WorkSpaceManager.Shared.DTOs;
using WorkSpaceManager.Shared.Models;
using WorkSpaceManager.SpaceManagementService.Data;
using WorkSpaceManager.SpaceManagementService.Services;
using Xunit;

namespace WorkSpaceManager.SpaceManagementService.UnitTests;

public class DeskServiceTests
{
    private static readonly Guid Tenant = Guid.NewGuid();

    private static (SpaceDbContext Db, Floor Floor) Seed()
    {
        var db = new SpaceDbContext(new DbContextOptionsBuilder<SpaceDbContext>()
            .UseInMemoryDatabase(Guid.NewGuid().ToString())
            .Options);
        var building = new Building { TenantId = Tenant, Name = "B1" };
        var floor = new Floor { TenantId = Tenant, BuildingId = building.Id, Name = "F1" };
        db.AddRange(building, floor);
        db.SaveChanges();
        return (db, floor);
    }

    [Fact]
    public async Task Creates_desk_on_existing_floor()
    {
        var (db, floor) = Seed();
        var sut = new DeskService(db, NullLogger<DeskService>.Instance);

        var result = await sut.CreateDeskAsync(Tenant, new CreateDeskRequest { FloorId = floor.Id, DeskNumber = "D-01" });

        Assert.True(result.Success);
        Assert.Equal(1, await db.Desks.CountAsync());
    }

    [Fact]
    public async Task Rejects_desk_on_unknown_floor()
    {
        var (db, _) = Seed();
        var sut = new DeskService(db, NullLogger<DeskService>.Instance);

        var result = await sut.CreateDeskAsync(Tenant, new CreateDeskRequest { FloorId = Guid.NewGuid(), DeskNumber = "D-01" });

        Assert.False(result.Success);
    }

    [Fact]
    public async Task Rejects_duplicate_desk_number_on_same_floor()
    {
        var (db, floor) = Seed();
        var sut = new DeskService(db, NullLogger<DeskService>.Instance);
        await sut.CreateDeskAsync(Tenant, new CreateDeskRequest { FloorId = floor.Id, DeskNumber = "D-01" });

        var result = await sut.CreateDeskAsync(Tenant, new CreateDeskRequest { FloorId = floor.Id, DeskNumber = "D-01" });

        Assert.False(result.Success);
    }

    [Fact]
    public async Task Does_not_see_floors_of_other_tenants()
    {
        var (db, floor) = Seed();
        var sut = new DeskService(db, NullLogger<DeskService>.Instance);

        var result = await sut.CreateDeskAsync(Guid.NewGuid(), new CreateDeskRequest { FloorId = floor.Id, DeskNumber = "D-02" });

        Assert.False(result.Success);
    }
}
