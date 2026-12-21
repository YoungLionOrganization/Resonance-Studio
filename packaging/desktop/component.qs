function Component() {}

Component.prototype.createOperations = function() {
    component.createOperations();
    var script = "@TargetDir@/share/resonance-studio/desktop/register.sh";
    component.addOperation("Execute", "/bin/bash", script, "install",
                           "UNDOEXECUTE", "/bin/bash", script, "remove");
};
