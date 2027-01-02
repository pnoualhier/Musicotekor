/**
 * Is this page open on another device of the network? On the computer it is always served by 127.0.0.1;
 * phones come through a second entry, with its own address and a limited list of actions.
 * Elements marked with the class « computer-only » are hidden there, and the server refuses them anyway.
 */
export const isPhoneAddress = (hostname: string): boolean => !/^(localhost|127(\.\d+){3}|\[::1\]|)$/.test(hostname);

export const isPhone = isPhoneAddress(window.location.hostname);
