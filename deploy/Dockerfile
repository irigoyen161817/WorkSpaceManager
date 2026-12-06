# Imagen común para los microservicios .NET. Se parametriza con el proyecto y la dll de cada uno.
FROM mcr.microsoft.com/dotnet/sdk:8.0 AS build
ARG PROJECT
WORKDIR /src
COPY Directory.Build.props ./
COPY WorkSpaceManager_FullStack/src/ WorkSpaceManager_FullStack/src/
RUN dotnet publish "$PROJECT" -c Release -o /app /p:UseAppHost=false

FROM mcr.microsoft.com/dotnet/aspnet:8.0
ARG DLL
ARG VERSION=dev
LABEL org.opencontainers.image.source="https://github.com/irigoyen161817/WorkSpaceManager" \
      org.opencontainers.image.version="${VERSION}"
ENV ASPNETCORE_URLS=http://+:8080 \
    APP_DLL=${DLL} \
    APP_VERSION=${VERSION}
WORKDIR /app
COPY --from=build /app .
USER app
EXPOSE 8080
ENTRYPOINT ["sh", "-c", "exec dotnet \"$APP_DLL\""]
