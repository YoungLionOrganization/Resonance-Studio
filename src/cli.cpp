#include "local_session.h"
#include <QCommandLineParser>
#include <QElapsedTimer>
#include <QTextStream>
#include <QUuid>

int main(int argc,char **argv)
{
    QCoreApplication app(argc,argv);
    app.setOrganizationName("YoungLion");
    app.setApplicationName("Resonance Studio");
    QCommandLineParser parser;
    parser.setApplicationDescription("Control an explicitly enabled local YoungLion Resonance Studio session.");
    parser.addHelpOption();
#ifdef RESONANCE_CLI_SMOKE
    QCommandLineOption smokeDirectory("smoke-session-directory","Use an isolated test endpoint.","directory");
    smokeDirectory.setFlags(QCommandLineOption::HiddenFromHelp);
    parser.addOption(smokeDirectory);
#endif
    parser.addPositionalArgument("command","status | capabilities | hardware | models list | queue list|pause|resume | job status|result|diagnostics|cancel|retry ID | generate JSON | call METHOD [JSON]");
    parser.process(app);
    const auto args=parser.positionalArguments();
    QString method;
    QJsonObject params;
    QTextStream err(stderr);
    if (args==QStringList{"status"}) method="status";
    else if (args==QStringList{"capabilities"}) method="capabilities";
    else if (args==QStringList{"models","list"}) method="models.list";
    else if (args==QStringList{"hardware"}) method="hardware.status";
    else if (args.size()==2 && args[0]=="queue" && QStringList{"list","pause","resume"}.contains(args[1])) method="queue."+args[1];
    else if (args.size()==3 && args[0]=="job" && QStringList{"status","result","diagnostics","cancel","retry"}.contains(args[1])) {
        method="job."+args[1]; params.insert("job_id",args[2]);
    } else if ((args.size()==2 && args[0]=="generate") || ((args.size()==2 || args.size()==3) && args[0]=="call")) {
        const bool generate=args[0]=="generate";
        method=generate?QString("generate"):args[1];
        if (generate || args.size()==3) {
            QJsonParseError parse{};
            const auto doc=QJsonDocument::fromJson(args[generate?1:2].toUtf8(),&parse);
            if (parse.error!=QJsonParseError::NoError || !doc.isObject()) {
                err<<"Expected a JSON object for params\n";return 2;
            }
            params=doc.object();
        }
    } else {
        err<<"Invalid command; use --help\n";return 2;
    }
#ifdef RESONANCE_CLI_SMOKE
    const auto where=parser.isSet(smokeDirectory) ? local_session::addressInDirectory(parser.value(smokeDirectory))
                                                  : local_session::address();
#else
    const auto where=local_session::address();
#endif
    if (!where.error.isEmpty()) { err<<where.error<<'\n';return 3; }
    QLocalSocket socket;
    socket.setReadBufferSize(local_session::MaxMessage+1);
    socket.connectToServer(where.endpoint);
    if (!socket.waitForConnected(3000)) {
        err<<"No reachable automation session. Start resonance-studio --automation. "<<socket.errorString()<<'\n';
        return 3;
    }
    const auto id=QUuid::createUuid().toString(QUuid::WithoutBraces);
    const QJsonObject request{{"version",local_session::Version},{"id",id},{"method",method},{"params",params}};
    const auto bytes=QJsonDocument(request).toJson(QJsonDocument::Compact)+'\n';
    if (bytes.size()>local_session::MaxMessage) { err<<"Request exceeds 64 KiB\n";return 2; }
    if (socket.write(bytes)!=bytes.size()) { err<<"Request write failed\n";return 3; }
    QElapsedTimer timer;
    timer.start();
    while (!socket.canReadLine() && timer.elapsed()<5000 && socket.bytesAvailable()<local_session::MaxMessage) {
        if (!socket.waitForReadyRead(qMax(1,5000-int(timer.elapsed())))) break;
    }
    const auto line=socket.readLine(local_session::MaxMessage+1);
    const auto response=QJsonDocument::fromJson(line);
    const auto obj=response.object();
    if (line.size()>local_session::MaxMessage || !line.endsWith('\n') || !response.isObject() ||
        obj.value("id").toString()!=id || obj.value("version").toInt()!=local_session::Version ||
        (obj.value("result").isObject()==obj.value("error").isObject())) {
        err<<"Invalid or incomplete session response\n";return 3;
    }
    QTextStream out(stdout);
    out<<QString::fromUtf8(QJsonDocument(obj).toJson(QJsonDocument::Compact))<<'\n';
    return obj.contains("error")?4:0;
}
