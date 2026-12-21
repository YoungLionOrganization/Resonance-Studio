function Controller() {}

Controller.prototype.IntroductionPageCallback = function() {
    var page = gui.currentPageWidget();
    if (!page || !page.MessageLabel)
        return;
    if (installer.isInstaller()) {
        page.MessageLabel.text = qsTr("Install YoungLion Resonance Studio for your account. Review the installation folder and required space before installing. Models are downloaded separately.");
    } else {
        page.MessageLabel.text = qsTr("Maintain YoungLion Resonance Studio. Updates and component changes require a configured repository. Removal keeps personal projects, models and external Python environments. Review your choice before confirming.");
    }
};
