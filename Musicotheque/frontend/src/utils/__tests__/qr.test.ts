import { describe, expect, it } from 'vitest';
import { QR_MAX_LENGTH, QR_SIZE, qrMatrix } from '../qr';
import { isPhoneAddress } from '../phone';

const ADDRESS = 'http://192.168.100.200:8766/#code=012345';
const show = (m: boolean[][]) => m.map((row) => row.map((dark) => (dark ? '#' : ' ')).join('')).join('\n');

/** Drawn by qrencode 4 (-v 4 -l M -8), with the mask it chose. */
const REFERENCE = `#######   #  #  ## #  ### #######
#     #  # # #####    # # #     #
# ### # ## # #   ##    #  # ### #
# ### # # #   ###   ###   # ### #
# ### # # # #  #  #     # # ### #
#     # ##   # ## # ##    #     #
####### # # # # # # # # # #######
        # #   ##  #  #  #
# #####  ## #### ## #     #####
### ## # ## #      # # ##### ####
##  #### #     ## #  #   #  # #
     #    ##  # #  # ## #   ####
##  # ##  ###     #  #  #   ## #
## ##  #  # # ####  # #  ### # ##
##  # ####  # #  ###  ###   ####
 ###   #  ####  # #### # # #  #
 ##  ###    # #  ####  #   ###  #
####       ##    # #  ###### ## #
  ##  ## #  #### #    # ##  # ##
  ###  # # # #  #####  # #  ###
 # # ##  # #   ##  #####    ## #
##        ##   # ##  #  #  #  # #
# #  ## # ## # ## # ##    ### ##
# #    ### ##  #  #  ## ## #  #
# ## ### ###  #####     ######  #
        #    #     # ## #   # # #
#######   ### ##  #  # ## # # ##
#     # ## #  # #    ## #   # ###
# ### # ##    ##  #  #  ###### ##
# ### # #  # ####   ###    ## # #
# ### # #######  # # #  #### ##
#     #   #   # #  ###  ##### #
####### ##### # #####  #  #### #`;

describe('QR code', () => {
  it('est identique à celui de qrencode, un programme indépendant', () => {
    const wanted = REFERENCE.split('\n').map((line) => line.padEnd(QR_SIZE)).join('\n');
    expect([0, 1, 2, 3, 4, 5, 6, 7].map((mask) => show(qrMatrix(ADDRESS, mask)))).toContain(wanted);
  });

  it('accepte l’adresse la plus longue possible et refuse de déborder', () => {
    expect(qrMatrix('http://255.255.255.255:65535/#code=123456')).toHaveLength(QR_SIZE);
    expect(qrMatrix('x'.repeat(QR_MAX_LENGTH))).toHaveLength(QR_SIZE);
    expect(() => qrMatrix('x'.repeat(QR_MAX_LENGTH + 1))).toThrow(RangeError);
  });
});

describe('reconnaître un téléphone', () => {
  it('à son adresse : l’ordinateur passe toujours par 127.0.0.1', () => {
    expect(['localhost', '127.0.0.1', '[::1]', ''].map(isPhoneAddress)).toEqual([false, false, false, false]);
    expect(['192.168.1.20', '10.0.0.4'].map(isPhoneAddress)).toEqual([true, true]);
  });
});
