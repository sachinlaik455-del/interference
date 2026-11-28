FROM golang:1.24-alpine AS build
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY . .
RUN go build -o /api .

FROM alpine:3.20
RUN adduser -D -H imagecard
COPY --from=build /api /usr/local/bin/api
USER imagecard
EXPOSE 8080
ENTRYPOINT ["/usr/local/bin/api"]
