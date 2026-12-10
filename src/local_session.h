#pragma once

#include <QCoreApplication>
#include <QCryptographicHash>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLocalServer>
#include <QLocalSocket>
#include <QLockFile>
#include <QStandardPaths>
#include <QTimer>
#include <QVariant>
#include <memory>
#include <functional>
#include <utility>
#ifdef Q_OS_UNIX
#include <cerrno>
#include <sys/stat.h>
#include <unistd.h>
#endif

namespace local_session {
inline constexpr qint64 MaxMessage = 64*1024;
inline constexpr int Version = 1;

struct Address {
    QString endpoint, lockPath, error;
};

#ifdef Q_OS_UNIX
inline bool isPrivateDirectory(const QString &dir)
{
    struct stat info{};
    return ::lstat(QFile::encodeName(dir).constData(),&info)==0 && S_ISDIR(info.st_mode) &&
        info.st_uid==getuid() && !(info.st_mode & 0077);
}
#endif

inline Address addressInDirectory(const QString &dir)
{
#ifdef Q_OS_UNIX
    if (!isPrivateDirectory(dir))
        return {{},{},"Local session directory is unavailable or not private"};
    return {QDir(dir).filePath("session.sock"),QDir(dir).filePath("session.lock"),{}};
#else
    if (dir.isEmpty() || !QDir().mkpath(dir))
        return {{},{},"Local session directory is unavailable"};
    const auto hash = QCryptographicHash::hash(dir.toUtf8(),QCryptographicHash::Sha256).toHex();
    return {"younglion-resonance-"+QString::fromLatin1(hash.left(32)),QDir(dir).filePath("session.lock"),{}};
#endif
}

inline Address address()
{
#ifdef Q_OS_UNIX
    // A private parent directory protects the socket on Unix systems
    // that do not enforce socket mode bits.
    const auto dir=QDir(QDir::tempPath()).filePath("younglion-resonance-"+QString::number(qulonglong(getuid())));
    ::mkdir(QFile::encodeName(dir).constData(),0700);
#else
    const auto dir=QStandardPaths::writableLocation(QStandardPaths::AppLocalDataLocation);
#endif
    return addressInDirectory(dir);
}

inline QJsonObject error(const QString &code, const QString &message)
{
    return {{"error",QJsonObject{{"code",code},{"message",message}}}};
}

inline QJsonObject result(const QJsonObject &data)
{
    return {{"result",data}};
}

// One bounded JSON Lines request and response per connection (v1).
// All callbacks run on the owning Qt event loop. No inference lives here.
class Server final : public QObject
{
public:
    using Handler = std::function<QJsonObject(const QString &,const QJsonObject &)>;
    explicit Server(Handler handler) : dispatch(std::move(handler))
    {
#ifndef Q_OS_UNIX
        server.setSocketOptions(QLocalServer::UserAccessOption);
#endif
        server.setMaxPendingConnections(8);
        connect(&server,&QLocalServer::newConnection,this,[this] {
            while (auto *client=server.nextPendingConnection()) {
                if (clients>=8) { client->abort(); client->deleteLater(); continue; }
                ++clients;
                client->setReadBufferSize(MaxMessage+1);
                connect(client,&QLocalSocket::disconnected,this,[this,client] {
                    --clients; client->deleteLater();
                });
                QTimer::singleShot(5000,client,[client] {
                    if (client->state()!=QLocalSocket::UnconnectedState) client->abort();
                });
                connect(client,&QLocalSocket::readyRead,this,[this,client] { receive(client); });
                receive(client);
            }
        });
    }

    ~Server() override { server.close(); }

    QString start(const Address &where)
    {
        if (!where.error.isEmpty()) return where.error;
        lock = std::make_unique<QLockFile>(where.lockPath);
        lock->setStaleLockTime(0);
        if (!lock->tryLock(0)) { lock.reset(); return "Another local session owns this endpoint"; }
#ifdef Q_OS_UNIX
        // The private directory enforces access on Unix. Plain bind also
        // avoids Qt's rename-based permission setup replacing a listener.
        if (const auto failure=prepareUnixEndpoint(where.endpoint); !failure.isEmpty()) {
            lock.reset();
            return failure;
        }
#endif
        if (!server.listen(where.endpoint)) {
            const auto message=server.errorString();
            lock.reset();
            return message;
        }
        return {};
    }

private:
#ifdef Q_OS_UNIX
    static QString prepareUnixEndpoint(const QString &endpoint)
    {
        const QFileInfo path(endpoint);
        if (!path.isAbsolute() || !isPrivateDirectory(path.absolutePath()))
            return "Local session directory is unavailable or not private";

        const auto name=QFile::encodeName(endpoint);
        struct stat existing{};
        if (::lstat(name.constData(),&existing)!=0) {
            if (errno==ENOENT) return {};
            return "Cannot inspect the local session endpoint";
        }
        if (!S_ISSOCK(existing.st_mode) || existing.st_uid!=getuid())
            return "Local session endpoint is not an owned socket";

        QLocalSocket probe;
        probe.connectToServer(endpoint);
        if (probe.isValid() || probe.waitForConnected(250))
            return "Another local session is listening on this endpoint";
        if (probe.error()!=QLocalSocket::ConnectionRefusedError)
            return "Cannot confirm that the local session endpoint is stale";

        struct stat current{};
        if (::lstat(name.constData(),&current)!=0 || current.st_dev!=existing.st_dev ||
            current.st_ino!=existing.st_ino || !S_ISSOCK(current.st_mode) ||
            current.st_uid!=getuid())
            return "Local session endpoint changed during startup";
        if (::unlink(name.constData())!=0)
            return "Cannot remove the stale local session socket";
        return {};
    }
#endif

    void receive(QLocalSocket *client)
    {
        if (client->property("answered").toBool()) return;
        if (!client->canReadLine() && client->bytesAvailable()<MaxMessage) return;
        const auto line=client->readLine(MaxMessage+1);
        QJsonObject reply;
        QString id;
        if (line.size()>MaxMessage || !line.endsWith('\n')) {
            reply=error("message_too_large","Request exceeds the 64 KiB frame limit");
        } else {
            QJsonParseError parse{};
            const auto doc=QJsonDocument::fromJson(line,&parse);
            const auto request=doc.object();
            id=request.value("id").toString();
            const auto method=request.value("method").toString();
            if (parse.error!=QJsonParseError::NoError || !doc.isObject() ||
                id.isEmpty() || id.size()>128 || method.isEmpty() || method.size()>64 ||
                (request.contains("params") && !request.value("params").isObject())) {
                reply=error("invalid_request","Expected id, version, method and optional params object");
                if (id.size()>128) id.clear();
            } else if (request.value("version").toDouble()!=Version) {
                reply=error("unsupported_version","Supported protocol version: 1");
            } else {
                reply=dispatch(method,request.value("params").toObject());
            }
        }
        reply.insert("id",id);
        reply.insert("version",Version);
        auto bytes=QJsonDocument(reply).toJson(QJsonDocument::Compact)+'\n';
        if (bytes.size()>MaxMessage) {
            reply=error("response_too_large","Response exceeds the 64 KiB frame limit");
            reply.insert("id",id);reply.insert("version",Version);
            bytes=QJsonDocument(reply).toJson(QJsonDocument::Compact)+'\n';
        }
        client->setProperty("answered",true);
        // The client closes after its LF-terminated response. Disconnecting
        // a Windows named pipe here can discard bytes the client hasn't read.
        if (client->write(bytes)!=bytes.size()) client->abort();
    }

    std::unique_ptr<QLockFile> lock;
    Handler dispatch;
    int clients=0;
    QLocalServer server;
};
} // namespace local_session
