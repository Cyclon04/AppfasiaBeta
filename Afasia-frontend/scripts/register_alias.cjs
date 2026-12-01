global.__DEV__ = true;
process.env.EXPO_OS = 'web';
globalThis.expo = globalThis.expo || {
  EventEmitter: class EventEmitter {},
  modules: {},
};
const fs = require('fs');
const path = require('path');
const Module = require('module');
const origResolve = Module._resolveFilename;

Module._resolveFilename = function(req, parent, isMain, options) {
  if (req === 'react-native') {
    return origResolve.call(this, 'react-native-web', parent, isMain, options);
  }
  if (req === 'expo-av') {
    return origResolve.call(this, 'expo-av/build/Audio', parent, isMain, options);
  }
  if (req.startsWith('.') && parent && parent.filename) {
    const dir = path.dirname(parent.filename);
    const target = path.resolve(dir, req);
    if (!target.includes('.web')) {
      if (fs.existsSync(target + '.web.js')) {
        return origResolve.call(this, req + '.web', parent, isMain, options);
      }
      if (fs.existsSync(target + '.web.ts')) {
        return origResolve.call(this, req + '.web', parent, isMain, options);
      }
      if (fs.existsSync(target + '.web.tsx')) {
        return origResolve.call(this, req + '.web', parent, isMain, options);
      }
    }
  }
  return origResolve.call(this, req, parent, isMain, options);
};
