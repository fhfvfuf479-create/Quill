/****************************************************************************
** Minimal QWebChannel for PyQt6
** Based on Qt QWebChannel protocol
** Fixed: handles multiple responses per id, no for...of loops
****************************************************************************/
"use strict";

var QWebChannelMessageTypes = {
    signal: 1,
    propertyUpdate: 2,
    init: 3,
    idle: 4,
    debug: 5,
    invokeMethod: 6,
    connectToSignal: 7,
    disconnectFromSignal: 8,
    setProperty: 9,
    response: 10
};

var QWebChannel = function(transport, initCallback) {
    if (typeof transport !== "object" ||
        (typeof transport.send !== "function" && typeof transport.sendMessage !== "function")) {
        console.error("QWebChannel: transport must have send() or sendMessage()");
        return;
    }

    var channel = this;
    this.transport = transport;

    this.send = function(data) {
        if (typeof data !== "string") {
            data = JSON.stringify(data);
        }
        try {
            channel.transport.send(data);
        } catch (e1) {
            try {
                channel.transport.sendMessage(data);
            } catch (e2) {
                console.error("QWebChannel send failed:", e1, e2);
            }
        }
    };

    this.transport.onmessage = function(message) {
        var data;
        if (typeof message === "string") {
            data = message;
        } else if (message && message.data) {
            data = message.data;
        } else if (message && typeof message === "object") {
            data = message;
        } else {
            return;
        }

        if (typeof data === "string") {
            try {
                data = JSON.parse(data);
            } catch (e) {
                return;
            }
        }

        if (!data || typeof data.type !== "number") return;

        switch (data.type) {
            case QWebChannelMessageTypes.signal:
                channel.handleSignal(data);
                break;
            case QWebChannelMessageTypes.response:
                channel.handleResponse(data);
                break;
            case QWebChannelMessageTypes.propertyUpdate:
                channel.handlePropertyUpdate(data);
                break;
            default:
                break;
        }
    };

    this.execCallbacks = {};
    this.execId = 0;

    this.exec = function(data, callback) {
        if (!callback) {
            channel.send(data);
            return;
        }
        data.id = channel.execId++;
        channel.execCallbacks[data.id] = callback;
        channel.send(data);
    };

    this.objects = {};

    this.handleSignal = function(message) {
        var object = channel.objects[message.object];
        if (object) {
            object.signalEmitted(message.signal, message.args);
        }
    };

    this.handleResponse = function(message) {
        if (!message.hasOwnProperty("id")) return;
        var cb = channel.execCallbacks[message.id];
        if (typeof cb === "function") {
            cb(message.data);
            delete channel.execCallbacks[message.id];
        }
    };

    this.handlePropertyUpdate = function(message) {
        if (message.data && message.data.forEach) {
            message.data.forEach(function(item) {
                var object = channel.objects[item.object];
                if (object) {
                    object.propertyUpdate(item.signals, item.properties);
                }
            });
        }
        channel.exec({type: QWebChannelMessageTypes.idle});
    };

    this.debug = function(message) {
        channel.send({type: QWebChannelMessageTypes.debug, data: message});
    };

    // Send init
    var initDone = false;
    var initData = {};

    channel.exec({type: QWebChannelMessageTypes.init}, function(data) {
        initDone = true;
        // data might be the complete class info or a partial update
        // Merge into initData
        if (data && typeof data === "object") {
            for (var key in data) {
                if (data.hasOwnProperty(key)) {
                    initData[key] = data[key];
                }
            }
        }

        // Only proceed if we have the backend object
        if (initData.backend) {
            // Create proxy objects for all classes
            for (var objName in initData) {
                if (initData.hasOwnProperty(objName)) {
                    new QObjectProxy(objName, initData[objName], channel);
                }
            }
            // Unwrap properties on all objects
            var objKeys = Object.keys(channel.objects);
            for (var i = 0; i < objKeys.length; i++) {
                channel.objects[objKeys[i]].unwrapProperties();
            }
            if (initCallback) {
                initCallback(channel);
            }
            channel.exec({type: QWebChannelMessageTypes.idle});
        }
    });
};

function QObjectProxy(name, data, webChannel) {
    this.__id__ = name;
    webChannel.objects[name] = this;
    this.__objectSignals__ = {};
    this.__propertyCache__ = {};
    var object = this;

    this.unwrapQObject = function(response) {
        if (response instanceof Array) {
            return response.map(function(qobj) { return object.unwrapQObject(qobj); });
        }
        if (!(response instanceof Object)) return response;
        if (!response["__QObject*__"] || response.id === undefined) {
            var jObj = {};
            var keys = Object.keys(response);
            for (var i = 0; i < keys.length; i++) {
                jObj[keys[i]] = object.unwrapQObject(response[keys[i]]);
            }
            return jObj;
        }
        var objectId = response.id;
        if (webChannel.objects[objectId]) return webChannel.objects[objectId];
        if (!response.data) return;
        var qObject = new QObjectProxy(objectId, response.data, webChannel);
        qObject.destroyed.connect(function() {
            if (webChannel.objects[objectId] === qObject) {
                delete webChannel.objects[objectId];
                var keys = Object.keys(qObject);
                for (var i = 0; i < keys.length; i++) {
                    delete qObject[keys[i]];
                }
            }
        });
        qObject.unwrapProperties();
        return qObject;
    };

    this.unwrapProperties = function() {
        var propKeys = Object.keys(object.__propertyCache__);
        for (var i = 0; i < propKeys.length; i++) {
            object.__propertyCache__[propKeys[i]] = object.unwrapQObject(object.__propertyCache__[propKeys[i]]);
        }
    };

    function addSignal(signalData, isPropertyNotifySignal) {
        var signalName = signalData[0];
        var signalIndex = signalData[1];
        object[signalName] = {
            connect: function(callback) {
                if (typeof callback !== "function") return;
                object.__objectSignals__[signalIndex] = object.__objectSignals__[signalIndex] || [];
                object.__objectSignals__[signalIndex].push(callback);
                if (isPropertyNotifySignal) return;
                if (signalName === "destroyed") return;
                if (object.__objectSignals__[signalIndex].length === 1) {
                    webChannel.exec({
                        type: QWebChannelMessageTypes.connectToSignal,
                        object: object.__id__,
                        signal: signalIndex
                    });
                }
            },
            disconnect: function(callback) {
                object.__objectSignals__[signalIndex] = (object.__objectSignals__[signalIndex] || []).filter(function(c) {
                    return c != callback;
                });
                if (!isPropertyNotifySignal && object.__objectSignals__[signalIndex].length === 0) {
                    webChannel.exec({
                        type: QWebChannelMessageTypes.disconnectFromSignal,
                        object: object.__id__,
                        signal: signalIndex
                    });
                }
            }
        };
    }

    function invokeSignalCallbacks(signalName, signalArgs) {
        var connections = object.__objectSignals__[signalName];
        if (connections) {
            connections.forEach(function(callback) {
                callback.apply(callback, signalArgs);
            });
        }
    }

    this.propertyUpdate = function(signals, propertyMap) {
        var propKeys = Object.keys(propertyMap);
        for (var i = 0; i < propKeys.length; i++) {
            object.__propertyCache__[propKeys[i]] = this.unwrapQObject(propertyMap[propKeys[i]]);
        }
        var signalKeys = Object.keys(signals);
        for (var j = 0; j < signalKeys.length; j++) {
            invokeSignalCallbacks(signalKeys[j], signals[signalKeys[j]]);
        }
    };

    this.signalEmitted = function(signalName, signalArgs) {
        invokeSignalCallbacks(signalName, this.unwrapQObject(signalArgs));
    };

    function addMethod(methodData) {
        var methodName = methodData[0];
        var methodIdx = methodData[1];
        var invokedMethod = (methodName[methodName.length - 1] === ")") ? methodIdx : methodName;

        object[methodName] = function() {
            var args = [];
            var callback, errCallback;
            for (var i = 0; i < arguments.length; i++) {
                var argument = arguments[i];
                if (typeof argument === "function") {
                    callback = argument;
                } else {
                    args.push(argument);
                }
            }
            var result;
            if (!callback && typeof(Promise) === "function") {
                result = new Promise(function(resolve, reject) {
                    callback = resolve;
                    errCallback = reject;
                });
            }
            webChannel.exec({
                type: QWebChannelMessageTypes.invokeMethod,
                object: object.__id__,
                method: invokedMethod,
                args: args
            }, function(response) {
                if (response !== undefined) {
                    var r = object.unwrapQObject(response);
                    if (callback) {
                        callback(r);
                    }
                } else if (errCallback) {
                    errCallback();
                }
            });
            return result;
        };
    }

    function bindGetterSetter(propertyInfo) {
        var propertyIndex = propertyInfo[0];
        var propertyName = propertyInfo[1];
        var notifySignalData = propertyInfo[2];
        object.__propertyCache__[propertyIndex] = propertyInfo[3];

        if (notifySignalData) {
            if (notifySignalData[0] === 1) {
                notifySignalData[0] = propertyName + "Changed";
            }
            addSignal(notifySignalData, true);
        }

        Object.defineProperty(object, propertyName, {
            configurable: true,
            get: function() {
                return object.__propertyCache__[propertyIndex];
            },
            set: function(value) {
                if (value === undefined) return;
                object.__propertyCache__[propertyIndex] = value;
                webChannel.exec({
                    type: QWebChannelMessageTypes.setProperty,
                    object: object.__id__,
                    property: propertyIndex,
                    value: value
                });
            }
        });
    }

    if (data.methods) data.methods.forEach(addMethod);
    if (data.properties) data.properties.forEach(bindGetterSetter);
    if (data.signals) data.signals.forEach(function(signal) { addSignal(signal, false); });
    if (data.enums) Object.assign(object, data.enums);
}
